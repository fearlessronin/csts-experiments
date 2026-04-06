from __future__ import annotations

"""Run macrostate family ablations for the first UNSW results."""

import argparse
import csv
import json
import struct
import zlib

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from pipelines.common import repo_path, write_json
from pipelines.experiments.run_unsw_baselines import _load_records, _metrics, _split

SEED = 7
TARGET_SCALE = 60
ALL_SCALES = [30, 60, 300, 900]
FAMILY_PREFIXES = {
    'A': ['activity_'],
    'H': ['disorder_'],
    'S': ['structure_'],
    'V': ['volatility_'],
    'P': ['persistence_'],
    'D': ['deviation_'],
}
ABLATIONS = {
    'H_only': ['H'],
    'A_plus_H': ['A', 'H'],
    'A_H_V': ['A', 'H', 'V'],
    'A_H_S_V': ['A', 'H', 'S', 'V'],
    'full_A_H_S_V_P_D': ['A', 'H', 'S', 'V', 'P', 'D'],
}
EXCLUDE = {'window_id', 'scale_seconds', 'binary_label', 'primary_attack_category', 'window_start_order'}


def _feature_columns(records: list[dict], families: list[str]) -> list[str]:
    prefixes = tuple(prefix for family in families for prefix in FAMILY_PREFIXES[family])
    return [col for col in records[0].keys() if col not in EXCLUDE and col.startswith(prefixes)]


def _matrix(rows: list[dict], cols: list[str]) -> np.ndarray:
    return np.asarray([[0.0 if row[col] is None else float(row[col]) for col in cols] for row in rows], dtype=float)


def _stable_columns(x_train: np.ndarray, cols: list[str]) -> tuple[np.ndarray, list[str], list[str]]:
    keep = np.std(x_train, axis=0) > 0.0
    kept_cols = [col for col, flag in zip(cols, keep) if flag]
    dropped = [col for col, flag in zip(cols, keep) if not flag]
    return keep, kept_cols, dropped


def _write_simple_bar_png(path, labels: list[str], values: list[float], title: str) -> None:
    width, height = 960, 540
    image = np.full((height, width, 3), 255, dtype=np.uint8)
    image[60:62, 80:880] = 0
    image[60:460, 78:80] = 0
    max_val = max(values) if values else 1.0
    bar_width = 110
    gap = 35
    start_x = 120
    for idx, value in enumerate(values):
        x0 = start_x + idx * (bar_width + gap)
        x1 = x0 + bar_width
        bar_h = int((value / max_val) * 320) if max_val > 0 else 0
        y0 = 460 - bar_h
        image[y0:460, x0:x1] = np.array([52, 101, 164], dtype=np.uint8)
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


def run(scale_seconds: int = TARGET_SCALE) -> dict:
    records = _load_records(scale_seconds)
    train, test = _split(records)
    y_train = np.asarray([int(row['binary_label']) for row in train], dtype=int)
    y_test = np.asarray([int(row['binary_label']) for row in test], dtype=int)
    results = {
        'config': {
            'scale_seconds': scale_seconds,
            'classifier': 'logistic_regression',
            'split_strategy': 'chronological_60_40_by_window_start_order',
        },
        'ablations': {},
    }
    csv_rows = []
    for name, families in ABLATIONS.items():
        cols = _feature_columns(records, families)
        x_train = _matrix(train, cols)
        x_test = _matrix(test, cols)
        keep_mask, kept_cols, dropped_cols = _stable_columns(x_train, cols)
        x_train = x_train[:, keep_mask]
        x_test = x_test[:, keep_mask]
        model = Pipeline([
            ('scaler', StandardScaler()),
            ('clf', LogisticRegression(max_iter=400, random_state=SEED)),
        ])
        model.fit(x_train, y_train)
        scores = model.predict_proba(x_test)[:, 1]
        metrics = _metrics(y_test, scores)
        payload = {
            **metrics,
            'families': families,
            'input_column_count': len(cols),
            'used_column_count': len(kept_cols),
            'dropped_constant_columns': dropped_cols,
        }
        results['ablations'][name] = payload
        csv_rows.append({'stage': name, **payload})

    reports_dir = repo_path('data', 'artifacts', 'unsw_nb15', 'reports')
    tables_dir = repo_path('results', 'cyber_dynamics_1', 'tables')
    plots_dir = repo_path('results', 'cyber_dynamics_1', 'plots')
    reports_dir.mkdir(parents=True, exist_ok=True)
    tables_dir.mkdir(parents=True, exist_ok=True)
    plots_dir.mkdir(parents=True, exist_ok=True)

    write_json(reports_dir / 'unsw_ablation_metrics.json', results)
    csv_path = tables_dir / 'unsw_ablation_metrics.csv'
    with csv_path.open('w', newline='', encoding='utf-8') as handle:
        fieldnames = list(csv_rows[0].keys())
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(csv_rows)

    plot_path = plots_dir / 'unsw_ablation_bar.png'
    _write_simple_bar_png(plot_path, [row['stage'] for row in csv_rows], [row['auprc'] for row in csv_rows], 'UNSW Ablation AUPRC')

    print(json.dumps({
        'report_json': str(reports_dir / 'unsw_ablation_metrics.json'),
        'report_csv': str(csv_path),
        'plot': str(plot_path),
        'stages': list(ABLATIONS.keys()),
    }, indent=2))
    return results


def _write_grouped_scale_plot(path, labels: list[str], series: dict[str, list[float]]) -> None:
    width, height = 1100, 560
    image = np.full((height, width, 3), 255, dtype=np.uint8)
    image[60:62, 80:1000] = 0
    image[60:460, 78:80] = 0
    colors = [np.array([52, 101, 164], dtype=np.uint8), np.array([196, 78, 82], dtype=np.uint8), np.array([85, 168, 104], dtype=np.uint8), np.array([129, 114, 179], dtype=np.uint8)]
    max_val = max((max(vals) for vals in series.values()), default=1.0)
    group_width = 190
    bar_width = 32
    start_x = 120
    for idx, label in enumerate(labels):
        base_x = start_x + idx * group_width
        for jdx, (series_name, vals) in enumerate(series.items()):
            value = vals[idx]
            x0 = base_x + jdx * (bar_width + 8)
            x1 = x0 + bar_width
            bar_h = int((value / max_val) * 320) if max_val > 0 else 0
            y0 = 460 - bar_h
            image[y0:460, x0:x1] = colors[jdx % len(colors)]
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


def run_all_scales(scales: list[int] | None = None) -> dict:
    scales = scales or ALL_SCALES
    combined = {
        'config': {
            'scales': scales,
            'classifier': 'logistic_regression',
            'split_strategy': 'chronological_60_40_by_window_start_order',
        },
        'per_scale': {},
    }
    csv_rows = []
    best_rows = []
    for scale in scales:
        result = run(scale_seconds=scale)
        combined['per_scale'][str(scale)] = result
        best_stage = max(result['ablations'].items(), key=lambda kv: kv[1]['auprc'])
        best_rows.append({'scale_seconds': scale, 'stage': best_stage[0], 'auprc': best_stage[1]['auprc']})
        for stage_name, metrics in result['ablations'].items():
            row = {'scale_seconds': scale, 'stage': stage_name}
            row.update(metrics)
            csv_rows.append(row)

    reports_dir = repo_path('data', 'artifacts', 'unsw_nb15', 'reports')
    tables_dir = repo_path('results', 'cyber_dynamics_1', 'tables')
    plots_dir = repo_path('results', 'cyber_dynamics_1', 'plots')
    write_json(reports_dir / 'unsw_ablation_metrics_all_scales.json', combined)
    csv_path = tables_dir / 'unsw_ablation_metrics_all_scales.csv'
    with csv_path.open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(csv_rows[0].keys()))
        writer.writeheader()
        writer.writerows(csv_rows)

    plot_path = plots_dir / 'unsw_ablation_by_scale.png'
    stage_order = list(ABLATIONS.keys())
    series = {str(scale): [next(row['auprc'] for row in csv_rows if row['scale_seconds'] == scale and row['stage'] == stage) for stage in stage_order] for scale in scales}
    _write_grouped_scale_plot(plot_path, stage_order, series)

    best_plot_path = plots_dir / 'unsw_best_ablation_per_scale.png'
    _write_simple_bar_png(best_plot_path, [str(row['scale_seconds']) for row in best_rows], [row['auprc'] for row in best_rows], 'Best ablation per scale')

    print(json.dumps({
        'report_json': str(reports_dir / 'unsw_ablation_metrics_all_scales.json'),
        'report_csv': str(csv_path),
        'plots': [str(plot_path), str(best_plot_path)],
        'scales': scales,
    }, indent=2))
    return combined


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--scale', type=int, default=TARGET_SCALE)
    parser.add_argument('--all-scales', action='store_true')
    args = parser.parse_args()
    if args.all_scales:
        run_all_scales()
    else:
        run(scale_seconds=args.scale)
