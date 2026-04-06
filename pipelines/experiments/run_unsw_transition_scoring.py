from __future__ import annotations

"""Run first-pass transition-aware scoring on UNSW macrostate windows."""

import argparse
import csv
import json
import re
import struct
import zlib

import numpy as np
import pyarrow.compute as pc
import pyarrow.dataset as ds
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from pipelines.common import repo_path, write_json
from pipelines.experiments.split_utils import choose_viable_split, load_split_config

SEED = 7
TARGET_SCALE = 60
ALL_SCALES = [30, 60, 300, 900]
EXCLUDE = {'window_id', 'scale_seconds', 'binary_label', 'primary_attack_category'}
WINDOW_ID_RE = re.compile(r'window::\d+::(\d+)')


def _simple_bar_png(path, labels: list[str], values: list[float]) -> None:
    width, height = 840, 480
    image = np.full((height, width, 3), 255, dtype=np.uint8)
    image[50:52, 70:760] = 0
    image[50:400, 68:70] = 0
    max_val = max(values) if values else 1.0
    bar_width = 120
    gap = 60
    start_x = 120
    for idx, value in enumerate(values):
        x0 = start_x + idx * (bar_width + gap)
        x1 = x0 + bar_width
        bar_h = int((value / max_val) * 280) if max_val > 0 else 0
        y0 = 400 - bar_h
        image[y0:400, x0:x1] = np.array([190, 80, 70], dtype=np.uint8)
    raw = b''.join(b'\x00' + image[y].tobytes() for y in range(height))
    compressor = zlib.compress(raw, 9)
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack('!I', len(data)) + tag + data + struct.pack('!I', zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('!2I5B', width, height, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', compressor)
    png += chunk(b'IEND', b'')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def _best_f1(y_true: np.ndarray, scores: np.ndarray) -> tuple[float, float]:
    from sklearn.metrics import precision_recall_curve
    precision, recall, thresholds = precision_recall_curve(y_true, scores)
    f1 = np.divide(2 * precision * recall, precision + recall, out=np.zeros_like(precision), where=(precision + recall) > 0)
    idx = int(np.nanargmax(f1))
    threshold = float(thresholds[max(idx - 1, 0)]) if len(thresholds) else 0.5
    return float(np.nanmax(f1)), threshold


def _metrics(y_true: np.ndarray, scores: np.ndarray) -> dict[str, float]:
    from sklearn.metrics import average_precision_score, roc_auc_score
    best_f1, threshold = _best_f1(y_true, scores)
    return {
        'auroc': float(roc_auc_score(y_true, scores)),
        'auprc': float(average_precision_score(y_true, scores)),
        'best_f1': best_f1,
        'best_threshold': threshold,
    }


def _window_start(window_id: str) -> int:
    match = WINDOW_ID_RE.fullmatch(window_id)
    if not match:
        raise ValueError(f'Unexpected window id: {window_id}')
    return int(match.group(1))


def _load_scale_tables(scale_seconds: int):
    macro = ds.dataset(repo_path('data', 'derived', 'unsw_nb15', 'macrostates', 'macrostates.parquet'), format='parquet').to_table(filter=pc.equal(ds.field('scale_seconds'), scale_seconds))
    pairs = ds.dataset(repo_path('data', 'derived', 'unsw_nb15', 'transition_pairs', 'transition_pairs.parquet'), format='parquet').to_table(filter=pc.equal(ds.field('scale_seconds'), scale_seconds))
    return macro.to_pylist(), pairs.to_pylist()


def _matrix(rows: list[dict], cols: list[str]) -> np.ndarray:
    return np.asarray([[0.0 if row[col] is None else float(row[col]) for col in cols] for row in rows], dtype=float)


def run(scale_seconds: int = TARGET_SCALE, split_config_path: str | None = None, report_suffix: str = '') -> dict:
    macro_rows, pair_rows = _load_scale_tables(scale_seconds)
    feature_cols = [col for col in macro_rows[0].keys() if col not in EXCLUDE]
    windows_by_id = {row['window_id']: row for row in macro_rows}
    usable = []
    for pair in pair_rows:
        src = windows_by_id[pair['src_window_id']]
        dst = windows_by_id[pair['dst_window_id']]
        usable.append({
            'pair_id': pair['pair_id'],
            'transition_anomalous': int(pair['transition_anomalous']),
            'dst_start': _window_start(pair['dst_window_id']),
            'src_features': np.asarray([0.0 if src[col] is None else float(src[col]) for col in feature_cols], dtype=float),
            'dst_features': np.asarray([0.0 if dst[col] is None else float(dst[col]) for col in feature_cols], dtype=float),
        })
    usable.sort(key=lambda row: row['dst_start'])
    if split_config_path:
        config = load_split_config(split_config_path)
        train, test, manifest = choose_viable_split(usable, config, scale_seconds, label_key='transition_anomalous', order_key='dst_start')
        split_strategy = manifest.split_strategy
    else:
        split_idx = int(len(usable) * 0.6)
        train = usable[:split_idx]
        test = usable[split_idx:]
        split_strategy = 'chronological_60_40_by_dst_window_order'
    y_train = np.asarray([row['transition_anomalous'] for row in train], dtype=int)
    y_test = np.asarray([row['transition_anomalous'] for row in test], dtype=int)

    x_state_train = np.vstack([row['dst_features'] for row in train])
    x_state_test = np.vstack([row['dst_features'] for row in test])
    x_delta_train = np.vstack([row['dst_features'] - row['src_features'] for row in train])
    x_delta_test = np.vstack([row['dst_features'] - row['src_features'] for row in test])

    state_model = Pipeline([('scaler', StandardScaler()), ('clf', LogisticRegression(max_iter=400, random_state=SEED))])
    transition_model = Pipeline([('scaler', StandardScaler()), ('clf', LogisticRegression(max_iter=400, random_state=SEED))])
    state_model.fit(x_state_train, y_train)
    transition_model.fit(x_delta_train, y_train)

    state_scores = state_model.predict_proba(x_state_test)[:, 1]
    transition_scores = transition_model.predict_proba(x_delta_test)[:, 1]
    fused_scores = 0.5 * state_scores + 0.5 * transition_scores

    results = {
        'config': {
            'scale_seconds': scale_seconds,
            'split_strategy': 'blocked_chronological_viable' if split_config_path else 'chronological_60_40_by_dst_window_order',
            'pair_count': len(usable),
            'feature_count': len(feature_cols),
        },
        'scores': {
            'state_only': _metrics(y_test, state_scores),
            'transition_only': _metrics(y_test, transition_scores),
            'fused': _metrics(y_test, fused_scores),
        },
    }

    reports_dir = repo_path('data', 'artifacts', 'unsw_nb15', 'reports')
    tables_dir = repo_path('results', 'cyber_dynamics_1', 'tables')
    plots_dir = repo_path('results', 'cyber_dynamics_1', 'plots')
    reports_dir.mkdir(parents=True, exist_ok=True)
    tables_dir.mkdir(parents=True, exist_ok=True)
    plots_dir.mkdir(parents=True, exist_ok=True)

    suffix = f'_{report_suffix}' if report_suffix else ''
    write_json(reports_dir / f'unsw_transition_metrics{suffix}.json', results)
    csv_path = tables_dir / f'unsw_transition_metrics{suffix}.csv'
    rows = []
    for name, metrics in results['scores'].items():
        rows.append({'method': name, **metrics})
    with csv_path.open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    plot_path = plots_dir / f'unsw_transition_comparison{suffix}.png'
    _simple_bar_png(plot_path, [row['method'] for row in rows], [row['auprc'] for row in rows])

    print(json.dumps({
        'report_json': str(reports_dir / f'unsw_transition_metrics{suffix}.json'),
        'report_csv': str(csv_path),
        'plot': str(plot_path),
        'methods': list(results['scores'].keys()),
    }, indent=2))
    return results


def _write_grouped_scale_plot(path, labels: list[str], series: dict[str, list[float]]) -> None:
    width, height = 980, 520
    image = np.full((height, width, 3), 255, dtype=np.uint8)
    image[60:62, 80:900] = 0
    image[60:440, 78:80] = 0
    colors = [np.array([190, 80, 70], dtype=np.uint8), np.array([65, 130, 196], dtype=np.uint8), np.array([90, 160, 95], dtype=np.uint8), np.array([129, 114, 179], dtype=np.uint8)]
    max_val = max((max(vals) for vals in series.values()), default=1.0)
    group_width = 180
    bar_width = 42
    start_x = 120
    for idx, label in enumerate(labels):
        base_x = start_x + idx * group_width
        for jdx, (series_name, vals) in enumerate(series.items()):
            value = vals[idx]
            x0 = base_x + jdx * (bar_width + 10)
            x1 = x0 + bar_width
            bar_h = int((value / max_val) * 300) if max_val > 0 else 0
            y0 = 440 - bar_h
            image[y0:440, x0:x1] = colors[jdx % len(colors)]
    raw = b''.join(b'\x00' + image[y].tobytes() for y in range(height))
    compressor = zlib.compress(raw, 9)
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack('!I', len(data)) + tag + data + struct.pack('!I', zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('!2I5B', width, height, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', compressor)
    png += chunk(b'IEND', b'')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def run_all_scales(scales: list[int] | None = None, split_config_path: str | None = None, report_suffix: str = 'all_scales') -> dict:
    scales = scales or ALL_SCALES
    combined = {
        'config': {
            'scales': scales,
            'split_strategy': 'blocked_chronological_viable' if split_config_path else 'chronological_60_40_by_dst_window_order',
        },
        'per_scale': {},
    }
    csv_rows = []
    for scale in scales:
        result = run(scale_seconds=scale, split_config_path=split_config_path, report_suffix=report_suffix if report_suffix != 'all_scales' else '')
        combined['per_scale'][str(scale)] = result
        for method, metrics in result['scores'].items():
            row = {'scale_seconds': scale, 'method': method}
            row.update(metrics)
            csv_rows.append(row)

    reports_dir = repo_path('data', 'artifacts', 'unsw_nb15', 'reports')
    tables_dir = repo_path('results', 'cyber_dynamics_1', 'tables')
    plots_dir = repo_path('results', 'cyber_dynamics_1', 'plots')
    write_json(reports_dir / f'unsw_transition_metrics_{report_suffix}.json', combined)
    csv_path = tables_dir / f'unsw_transition_metrics_{report_suffix}.csv'
    with csv_path.open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(csv_rows[0].keys()))
        writer.writeheader()
        writer.writerows(csv_rows)

    plot_path = plots_dir / f'unsw_transition_by_scale_{report_suffix}.png'
    method_order = ['state_only', 'transition_only', 'fused']
    series = {str(scale): [next(row['auprc'] for row in csv_rows if row['scale_seconds'] == scale and row['method'] == method) for method in method_order] for scale in scales}
    _write_grouped_scale_plot(plot_path, method_order, series)

    print(json.dumps({
        'report_json': str(reports_dir / f'unsw_transition_metrics_{report_suffix}.json'),
        'report_csv': str(csv_path),
        'plot': str(plot_path),
        'scales': scales,
    }, indent=2))
    return combined


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--scale', type=int, default=TARGET_SCALE)
    parser.add_argument('--all-scales', action='store_true')
    parser.add_argument('--split-config', default=None)
    parser.add_argument('--report-suffix', default='all_scales')
    args = parser.parse_args()
    if args.all_scales:
        run_all_scales(split_config_path=args.split_config, report_suffix=args.report_suffix)
    else:
        run(scale_seconds=args.scale, split_config_path=args.split_config, report_suffix=args.report_suffix if args.report_suffix != 'all_scales' else '')
