from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import polars as pl

ROOT = Path(__file__).resolve().parents[2]
RAW_ROOT = ROOT / "data" / "raw"
_TS_FMT = "%Y-%m-%dT%H:%M:%S%z"


@dataclass
class ZDTEventDataset:
    rows: list[dict[str, Any]]
    feature_names: list[str]
    x: list[list[float]]
    y: list[int]
    destination_sets: list[set[str]]
    global_destination_history: set[str]


def _norm(v: Any) -> str:
    return str(v or '').strip().lower()


def _window_bucket_expr(ts_col: str, window_minutes: int) -> pl.Expr:
    return (
        (pl.col(ts_col).str.to_datetime(format=_TS_FMT, strict=False).dt.epoch(time_unit='s') // (window_minutes * 60))
        .cast(pl.Int64)
        .alias('window_bucket')
    )


def _flow_frame(env: str) -> tuple[pl.DataFrame, str]:
    if env == 'envA':
        df = pl.read_csv(RAW_ROOT / 'envA' / 'flow_envA.csv').with_columns([
            pl.col('src_ip').cast(pl.Utf8).alias('src_ip_norm'),
            pl.col('dst_ip').cast(pl.Utf8).alias('dst_ip_norm'),
            pl.col('dst_port').cast(pl.Int64),
            pl.col('bytes_out').cast(pl.Float64),
            pl.col('bytes_in').cast(pl.Float64),
            pl.col('label').cast(pl.Int8),
        ])
        return df, 'ts'
    if env == 'envB':
        df = pl.read_csv(RAW_ROOT / 'envB' / 'flow_envB.csv').with_columns([
            pl.col('client').cast(pl.Utf8).alias('src_ip_norm'),
            pl.col('server').cast(pl.Utf8).alias('dst_ip_norm'),
            pl.col('dport').cast(pl.Int64).alias('dst_port'),
            pl.col('tx_bytes').cast(pl.Float64).alias('bytes_out'),
            pl.col('rx_bytes').cast(pl.Float64).alias('bytes_in'),
            pl.col('label').cast(pl.Int8),
        ])
        return df, 'time_seen'
    raise ValueError(f'Unsupported env: {env}')


def load_zdt_event_rows(env: str, window_minutes: int = 30) -> list[dict[str, Any]]:
    flow_df, ts_col = _flow_frame(env)
    flow_df = flow_df.with_columns(_window_bucket_expr(ts_col, window_minutes))
    agg = (
        flow_df.group_by(['window_bucket', 'src_ip_norm'])
        .agg([
            pl.len().alias('src_ip_count'),
            pl.n_unique('dst_ip_norm').alias('dst_ip_count'),
            pl.n_unique('dst_port').alias('unique_ports'),
            (pl.sum('bytes_out') + pl.sum('bytes_in')).alias('total_bytes'),
            pl.col('dst_ip_norm').drop_nulls().alias('dst_ips'),
            pl.max('label').alias('label'),
        ])
        .sort(['window_bucket', 'src_ip_norm'])
    )
    rows: list[dict[str, Any]] = []
    for rec in agg.to_dicts():
        dsts = {_norm(v) for v in (rec.get('dst_ips') or []) if _norm(v)}
        rows.append({
            'env': env,
            'window_bucket': int(rec['window_bucket']),
                'src_ip_key': _norm(rec.get('src_ip_norm')), 
            'src_ip_count': int(rec.get('src_ip_count') or 0),
            'dst_ip_count': int(rec.get('dst_ip_count') or 0),
            'unique_ports': int(rec.get('unique_ports') or 0),
            'total_bytes': float(rec.get('total_bytes') or 0.0),
            'dst_ips': dsts,
            'label': int(rec.get('label') or 0),
        })
    return rows


def build_zdt_event_dataset(env: str, window_minutes: int = 30, *, destination_history: set[str] | None = None, progressive_training_history: bool = False) -> ZDTEventDataset:
    rows = load_zdt_event_rows(env, window_minutes=window_minutes)
    hist = set(destination_history or set())
    out_rows: list[dict[str, Any]] = []
    for r in rows:
        rr = dict(r)
        dsts = set(rr.get('dst_ips', set()))
        rr['new_dst_ratio'] = (sum(1 for d in dsts if d not in hist) / float(len(dsts))) if dsts else 0.0
        out_rows.append(rr)
        if progressive_training_history:
            hist.update(dsts)
    feature_names = ['src_ip_count', 'dst_ip_count', 'unique_ports', 'total_bytes', 'new_dst_ratio']
    x = [[float(r.get(name, 0.0)) for name in feature_names] for r in out_rows]
    y = [int(r['label']) for r in out_rows]
    dst_sets = [set(r.get('dst_ips', set())) for r in out_rows]
    gh = set()
    for ds in dst_sets:
        gh.update(ds)
    return ZDTEventDataset(out_rows, feature_names, x, y, dst_sets, gh)


def split_in_domain_time_order(dataset: ZDTEventDataset, train_fraction: float = 0.7) -> tuple[ZDTEventDataset, ZDTEventDataset]:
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

    def _subset(start: int, end: int) -> ZDTEventDataset:
        sub = rows[start:end]
        feat = list(dataset.feature_names)
        x = [[float(r.get(name, 0.0)) for name in feat] for r in sub]
        y = [int(r['label']) for r in sub]
        dst_sets = [set(r.get('dst_ips', set())) for r in sub]
        gh = set()
        for ds in dst_sets:
            gh.update(ds)
        return ZDTEventDataset(sub, feat, x, y, dst_sets, gh)

    return _subset(0, cut), _subset(cut, n)
