from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import polars as pl

ROOT = Path(__file__).resolve().parents[2]
RAW_ROOT = ROOT / 'data' / 'raw'
_TS_FMT = '%Y-%m-%dT%H:%M:%S%z'


@dataclass
class EventFeatureDataset:
    rows: list[dict[str, Any]]
    feature_names: list[str]
    x: list[list[float]]
    y: list[int]
    destination_sets: list[set[str]]
    global_destination_history: set[str]


def _norm_str(value: Any) -> str:
    if value is None:
        return ''
    return str(value).strip().lower()


def _safe_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    try:
        return float(value)
    except Exception:
        return default


def _window_bucket_expr(ts_col: str, window_minutes: int) -> pl.Expr:
    return (
        (pl.col(ts_col).str.to_datetime(format=_TS_FMT, strict=False).dt.epoch(time_unit='s') // (window_minutes * 60))
        .cast(pl.Int64)
        .alias('window_bucket')
    )


def _auth_frame(env: str) -> tuple[pl.DataFrame, str]:
    if env == 'envA':
        df = pl.read_csv(RAW_ROOT / 'envA' / 'auth_envA.csv').with_columns(
            [
                pl.col('user').cast(pl.Utf8).alias('user_key'),
                pl.col('src_ip').cast(pl.Utf8).alias('src_addr'),
                pl.col('dst_host').cast(pl.Utf8).alias('dst_key'),
                pl.col('result').cast(pl.Utf8).str.to_lowercase().is_in(['success', 'allow', 'allowed']).cast(pl.Int8).alias('is_success'),
                pl.col('label').cast(pl.Int8),
            ]
        )
        return df, 'ts'
    if env == 'envB':
        df = pl.read_csv(RAW_ROOT / 'envB' / 'auth_envB.csv').with_columns(
            [
                pl.col('acct').cast(pl.Utf8).alias('user_key'),
                pl.col('client_ip').cast(pl.Utf8).alias('src_addr'),
                pl.col('host').cast(pl.Utf8).alias('dst_key'),
                pl.col('outcome').cast(pl.Utf8).str.to_lowercase().is_in(['success', 'allow', 'allowed']).cast(pl.Int8).alias('is_success'),
                pl.col('label').cast(pl.Int8),
            ]
        )
        return df, 'event_time'
    raise ValueError(f'Unsupported env: {env}')


def _flow_frame(env: str) -> tuple[pl.DataFrame, str]:
    if env == 'envA':
        df = pl.read_csv(RAW_ROOT / 'envA' / 'flow_envA.csv').with_columns(
            [
                pl.col('src_ip').cast(pl.Utf8).alias('src_addr'),
                pl.col('bytes_out').cast(pl.Float64),
                pl.col('bytes_in').cast(pl.Float64),
                pl.col('label').cast(pl.Int8),
            ]
        )
        return df, 'ts'
    if env == 'envB':
        df = pl.read_csv(RAW_ROOT / 'envB' / 'flow_envB.csv').with_columns(
            [
                pl.col('client').cast(pl.Utf8).alias('src_addr'),
                pl.col('tx_bytes').cast(pl.Float64).alias('bytes_out'),
                pl.col('rx_bytes').cast(pl.Float64).alias('bytes_in'),
                pl.col('label').cast(pl.Int8),
            ]
        )
        return df, 'time_seen'
    raise ValueError(f'Unsupported env: {env}')


def _proc_frame(env: str) -> tuple[pl.DataFrame, str]:
    if env == 'envA':
        df = pl.read_csv(RAW_ROOT / 'envA' / 'procfile_envA.csv').with_columns(
            [
                pl.col('user').cast(pl.Utf8).alias('user_key'),
                pl.col('file_path').cast(pl.Utf8).alias('file_path_norm'),
                pl.col('op').cast(pl.Utf8).str.to_lowercase().alias('op_norm'),
                pl.col('label').cast(pl.Int8),
            ]
        )
        return df, 'ts'
    if env == 'envB':
        df = pl.read_csv(RAW_ROOT / 'envB' / 'procfile_envB.csv').with_columns(
            [
                pl.col('account').cast(pl.Utf8).alias('user_key'),
                pl.col('file_target').cast(pl.Utf8).alias('file_path_norm'),
                pl.col('action').cast(pl.Utf8).str.to_lowercase().alias('op_norm'),
                pl.col('label').cast(pl.Int8),
            ]
        )
        return df, 'event_ts'
    raise ValueError(f'Unsupported env: {env}')


def load_event_centric_rows(env: str, window_minutes: int = 30) -> list[dict[str, Any]]:
    auth_df, auth_ts = _auth_frame(env)
    flow_df, flow_ts = _flow_frame(env)
    proc_df, proc_ts = _proc_frame(env)

    auth_df = auth_df.with_columns(_window_bucket_expr(auth_ts, window_minutes))
    flow_df = flow_df.with_columns(_window_bucket_expr(flow_ts, window_minutes))
    proc_df = proc_df.with_columns(_window_bucket_expr(proc_ts, window_minutes))

    auth_minute = auth_df.with_columns(
        (pl.col(auth_ts).str.to_datetime(format=_TS_FMT, strict=False).dt.epoch(time_unit='s') // 60)
        .cast(pl.Int64)
        .alias('minute_bucket')
    )
    auth_burst = (
        auth_minute.group_by(['user_key', 'window_bucket', 'minute_bucket'])
        .agg(pl.len().alias('minute_auth_count'))
        .group_by(['user_key', 'window_bucket'])
        .agg(pl.max('minute_auth_count').alias('auth_burstiness'))
    )
    auth_agg = (
        auth_df.group_by(['user_key', 'window_bucket'])
        .agg(
            [
                pl.len().alias('auth_count'),
                pl.mean('is_success').alias('auth_success_rate'),
                pl.n_unique('dst_key').alias('unique_auth_destinations'),
                pl.col('dst_key').drop_nulls().alias('destinations'),
                pl.max('label').alias('auth_label'),
                pl.min(auth_ts).alias('auth_first_ts'),
            ]
        )
        .join(auth_burst, on=['user_key', 'window_bucket'], how='left')
        .with_columns(pl.col('auth_burstiness').fill_null(0))
    )

    addr_user_map = (
        auth_df.filter(pl.col('src_addr').is_not_null())
        .group_by(['window_bucket', 'src_addr', 'user_key'])
        .agg(pl.len().alias('cnt'))
        .sort(['window_bucket', 'src_addr', 'cnt'], descending=[False, False, True])
        .group_by(['window_bucket', 'src_addr'])
        .agg(pl.first('user_key').alias('user_key'))
    )
    flow_agg = (
        flow_df.join(addr_user_map, on=['window_bucket', 'src_addr'], how='left')
        .filter(pl.col('user_key').is_not_null())
        .group_by(['user_key', 'window_bucket'])
        .agg(
            [
                pl.len().alias('flow_count'),
                pl.sum('bytes_out').alias('flow_bytes_out_sum'),
                pl.sum('bytes_in').alias('flow_bytes_in_sum'),
                pl.max('label').alias('flow_label'),
            ]
        )
    )

    proc_agg = (
        proc_df.group_by(['user_key', 'window_bucket'])
        .agg(
            [
                pl.len().alias('process_exec_count'),
                pl.col('op_norm').is_in(['write', 'rename', 'modify', 'chmod']).sum().alias('file_write_count'),
                pl.n_unique('file_path_norm').alias('unique_files_touched'),
                pl.max('label').alias('proc_label'),
            ]
        )
    )

    key_df = pl.concat(
        [
            auth_agg.select(['user_key', 'window_bucket']),
            flow_agg.select(['user_key', 'window_bucket']),
            proc_agg.select(['user_key', 'window_bucket']),
        ],
        how='vertical_relaxed',
    ).unique().sort(['window_bucket', 'user_key'])

    base = (
        key_df
        .join(auth_agg, on=['user_key', 'window_bucket'], how='left')
        .join(flow_agg, on=['user_key', 'window_bucket'], how='left')
        .join(proc_agg, on=['user_key', 'window_bucket'], how='left')
        .with_columns(
            [
                pl.col('auth_count').fill_null(0),
                pl.col('auth_success_rate').fill_null(0.0),
                pl.col('unique_auth_destinations').fill_null(0),
                pl.col('auth_burstiness').fill_null(0),
                pl.col('destinations').fill_null(pl.lit([], dtype=pl.List(pl.Utf8))),
                pl.col('auth_label').fill_null(0),
                pl.col('flow_count').fill_null(0),
                pl.col('flow_bytes_out_sum').fill_null(0.0),
                pl.col('flow_bytes_in_sum').fill_null(0.0),
                pl.col('flow_label').fill_null(0),
                pl.col('process_exec_count').fill_null(0),
                pl.col('file_write_count').fill_null(0),
                pl.col('unique_files_touched').fill_null(0),
                pl.col('proc_label').fill_null(0),
            ]
        )
        .with_columns(pl.max_horizontal(['auth_label', 'flow_label', 'proc_label']).alias('label'))
    )

    rows: list[dict[str, Any]] = []
    for rec in base.to_dicts():
        rows.append(
            {
                'env': env,
                'user_key': _norm_str(rec.get('user_key')),
                'window_bucket': int(rec['window_bucket']),
                'auth_count': int(rec.get('auth_count') or 0),
                'auth_success_rate': _safe_float(rec.get('auth_success_rate'), 0.0),
                'unique_auth_destinations': int(rec.get('unique_auth_destinations') or 0),
                'auth_burstiness': int(rec.get('auth_burstiness') or 0),
                'flow_count': int(rec.get('flow_count') or 0),
                'flow_bytes_out_sum': _safe_float(rec.get('flow_bytes_out_sum'), 0.0),
                'flow_bytes_in_sum': _safe_float(rec.get('flow_bytes_in_sum'), 0.0),
                'process_exec_count': int(rec.get('process_exec_count') or 0),
                'file_write_count': int(rec.get('file_write_count') or 0),
                'unique_files_touched': int(rec.get('unique_files_touched') or 0),
                'label': int(rec.get('label') or 0),
                'destinations': {_norm_str(v) for v in (rec.get('destinations') or []) if _norm_str(v)},
            }
        )
    return rows


def build_event_centric_dataset(
    env: str,
    window_minutes: int = 30,
    *,
    destination_history: set[str] | None = None,
    progressive_training_history: bool = False,
) -> EventFeatureDataset:
    rows = load_event_centric_rows(env=env, window_minutes=window_minutes)

    # Temporary Milestone 4 debug setting per validation request:
    # disable history-based features and keep only simple per-window counts.
    output_rows: list[dict[str, Any]] = []
    for row in rows:
        rr = dict(row)
        rr['new_dst_ratio'] = 0.0
        output_rows.append(rr)

    feature_names = [
        'auth_count',
        'unique_auth_destinations',
        'process_exec_count',
    ]
    # Coarse clipping keeps the baseline simple and avoids trivially perfect ranking on extreme synthetic outliers.
    x = [
        [
            float(min(int(r.get('auth_count', 0) or 0), 8)),
            float(min(int(r.get('unique_auth_destinations', 0) or 0), 8)),
            float(min(int(r.get('process_exec_count', 0) or 0), 32)),
        ]
        for r in output_rows
    ]
    y = [int(r['label']) for r in output_rows]
    destination_sets = [set(r.get('destinations', set())) for r in output_rows]
    global_history = set()
    for ds in destination_sets:
        global_history.update(ds)
    return EventFeatureDataset(
        rows=output_rows,
        feature_names=feature_names,
        x=x,
        y=y,
        destination_sets=destination_sets,
        global_destination_history=global_history,
    )


def split_in_domain_time_order(dataset: EventFeatureDataset, train_fraction: float = 0.7) -> tuple[EventFeatureDataset, EventFeatureDataset]:
    rows = dataset.rows
    n = len(rows)
    cut = max(1, min(n - 1, int(n * train_fraction)))

    labels = [int(r.get('label', 0)) for r in rows]
    pos_idx = [i for i, v in enumerate(labels) if v == 1]
    if pos_idx:
        if sum(labels[:cut]) == 0:
            cut = max(cut, pos_idx[0] + 1)
        if sum(labels[cut:]) == 0 and len(pos_idx) >= 2:
            cut = min(cut, pos_idx[-1])
    cut = max(1, min(n - 1, cut))

    def _subset(start: int, end: int) -> EventFeatureDataset:
        sub_rows = rows[start:end]
        feature_names = list(dataset.feature_names)
        x = [[float(r.get(name, 0.0)) for name in feature_names] for r in sub_rows]
        y = [int(r['label']) for r in sub_rows]
        dest_sets = [set(r.get('destinations', set())) for r in sub_rows]
        hist = set()
        for ds in dest_sets:
            hist.update(ds)
        return EventFeatureDataset(sub_rows, feature_names, x, y, dest_sets, hist)

    return _subset(0, cut), _subset(cut, n)
