from __future__ import annotations

"""Run a simple first multiscale fusion experiment for UNSW."""

import argparse
import csv
import json
import math
import struct
import zlib

import numpy as np
import pyarrow.compute as pc
import pyarrow.dataset as ds
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from pipelines.common import repo_path, write_json
from pipelines.experiments.run_unsw_baselines import _metrics, _load_records, _split_with_policy
from pipelines.experiments.run_unsw_macrostate_ablation import ABLATIONS, _feature_columns, _matrix, _stable_columns

SEED = 7
REFERENCE_SCALE = 60
SCALES = [30, 60, 300, 900]
BEST_STAGE_BY_SCALE = {
    30: 'full_A_H_S_V_P_D',
    60: 'full_A_H_S_V_P_D',
    300: 'A_H_S_V',
    900: 'A_H_S_V',
}


def _simple_bar_png(path, labels: list[str], values: list[float]) -> None:
    width, height = 920, 500
    image = np.full((height, width, 3), 255, dtype=np.uint8)
    image[60:62, 80:840] = 0
    image[60:420, 78:80] = 0
    max_val = max(values) if values else 1.0
    bar_width = 150
    gap = 55
    start_x = 120
    for idx, value in enumerate(values):
        x0 = start_x + idx * (bar_width + gap)
        x1 = x0 + bar_width
        bar_h = int((value / max_val) * 300) if max_val > 0 else 0
        y0 = 420 - bar_h
        image[y0:420, x0:x1] = np.array([90, 120, 185], dtype=np.uint8)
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


def _window_projection_arrays(scale: int):
    table = ds.dataset(repo_path('data', 'derived', 'unsw_nb15', 'windows', 'windows.parquet'), format='parquet').to_table(
        filter=pc.equal(ds.field('scale_seconds'), scale),
        columns=['window_id', 'window_start_order', 'window_end_order'],
    )
    rows = sorted(table.to_pylist(), key=lambda row: int(row['window_start_order']))
    ids = [row['window_id'] for row in rows]
    midpoints = np.asarray([(int(row['window_start_order']) + int(row['window_end_order'])) / 2.0 for row in rows], dtype=float)
    return ids, midpoints


def _train_scale_model(scale: int, split_config_path: str | None = None):
    records = _load_records(scale)
    train, test, _ = _split_with_policy(records, split_config_path=split_config_path, scale_seconds=scale)
    stage = BEST_STAGE_BY_SCALE[scale]
    cols = _feature_columns(records, ABLATIONS[stage])
    x_train = _matrix(train, cols)
    x_all = _matrix(records, cols)
    keep_mask, _, _ = _stable_columns(x_train, cols)
    x_train = x_train[:, keep_mask]
    x_all = x_all[:, keep_mask]
    y_train = np.asarray([int(row['binary_label']) for row in train], dtype=int)
    model = Pipeline([
        ('scaler', StandardScaler()),
        ('clf', LogisticRegression(max_iter=400, random_state=SEED)),
    ])
    model.fit(x_train, y_train)
    scores = model.predict_proba(x_all)[:, 1]
    score_by_id = {row['window_id']: float(score) for row, score in zip(records, scores)}
    ids, midpoints = _window_projection_arrays(scale)
    projected_scores = np.asarray([score_by_id[window_id] for window_id in ids], dtype=float)
    return score_by_id, ids, midpoints, projected_scores


def _project_scores(ref_midpoints: np.ndarray, proj_midpoints: np.ndarray, proj_scores: np.ndarray) -> np.ndarray:
    indices = np.searchsorted(proj_midpoints, ref_midpoints)
    indices = np.clip(indices, 0, len(proj_midpoints) - 1)
    left = np.clip(indices - 1, 0, len(proj_midpoints) - 1)
    right = indices
    choose_left = np.abs(proj_midpoints[left] - ref_midpoints) <= np.abs(proj_midpoints[right] - ref_midpoints)
    final_idx = np.where(choose_left, left, right)
    return proj_scores[final_idx]


def run(split_config_path: str | None = None, report_suffix: str = '') -> dict:
    reference_records = _load_records(REFERENCE_SCALE)
    ref_train, reference_test, _ = _split_with_policy(reference_records, split_config_path=split_config_path, scale_seconds=REFERENCE_SCALE)
    ref_ids, ref_midpoints = _window_projection_arrays(REFERENCE_SCALE)
    ref_mid_by_id = {window_id: midpoint for window_id, midpoint in zip(ref_ids, ref_midpoints)}
    ref_test_midpoints = np.asarray([ref_mid_by_id[row['window_id']] for row in reference_test], dtype=float)
    ref_train_midpoints = np.asarray([ref_mid_by_id[row['window_id']] for row in ref_train], dtype=float)
    y_test = np.asarray([int(row['binary_label']) for row in reference_test], dtype=int)
    per_scale_scores = {}
    per_scale_train = {}
    cached_scale_models = {}
    for scale in SCALES:
        cached_scale_models[scale] = _train_scale_model(scale, split_config_path=split_config_path)
        _, _, proj_midpoints, proj_scores = cached_scale_models[scale]
        per_scale_scores[scale] = _project_scores(ref_test_midpoints, proj_midpoints, proj_scores)
        per_scale_train[scale] = _project_scores(ref_train_midpoints, proj_midpoints, proj_scores)

    strategies = {
        'score_max_fusion': np.max(np.vstack([per_scale_scores[s] for s in SCALES]), axis=0),
        'score_mean_fusion': np.mean(np.vstack([per_scale_scores[s] for s in SCALES]), axis=0),
    }

    ref_train_labels = np.asarray([int(row['binary_label']) for row in ref_train], dtype=int)
    fusion_train_matrix = np.vstack([per_scale_train[s] for s in SCALES]).T
    fusion_test_matrix = np.vstack([per_scale_scores[s] for s in SCALES]).T
    fusion_model = Pipeline([('scaler', StandardScaler()), ('clf', LogisticRegression(max_iter=300, random_state=SEED))])
    fusion_model.fit(fusion_train_matrix, ref_train_labels)
    strategies['stacked_logreg_fusion'] = fusion_model.predict_proba(fusion_test_matrix)[:, 1]

    suffix = f'_{report_suffix}' if report_suffix else '_all_scales'
    baseline = json.loads((repo_path('data', 'artifacts', 'unsw_nb15', 'reports', f'unsw_baseline_metrics{suffix}.json')).read_text(encoding='utf-8'))
    ablation = json.loads((repo_path('data', 'artifacts', 'unsw_nb15', 'reports', f'unsw_ablation_metrics{suffix}.json')).read_text(encoding='utf-8'))
    best_single_baseline = max((metrics['auprc'], scale, model) for scale, payload in baseline['per_scale'].items() for model, metrics in payload['models'].items() if metrics['auprc'] is not None and not math.isnan(metrics['auprc']))
    best_single_macro = max((metrics['auprc'], scale, stage) for scale, payload in ablation['per_scale'].items() for stage, metrics in payload['ablations'].items() if metrics['auprc'] is not None and not math.isnan(metrics['auprc']))

    results = {
        'config': {
            'reference_scale_seconds': REFERENCE_SCALE,
            'per_scale_best_macro_stage': BEST_STAGE_BY_SCALE,
            'fusion_scales': SCALES,
            'fusion_target': '60s_test_windows',
        },
        'best_single_scale_baseline': {
            'scale_seconds': int(best_single_baseline[1]),
            'model': best_single_baseline[2],
            'auprc': float(best_single_baseline[0]),
        },
        'best_single_scale_macrostate': {
            'scale_seconds': int(best_single_macro[1]),
            'stage': best_single_macro[2],
            'auprc': float(best_single_macro[0]),
        },
        'fusion_results': {name: _metrics(y_test, scores) for name, scores in strategies.items()},
    }

    reports_dir = repo_path('data', 'artifacts', 'unsw_nb15', 'reports')
    tables_dir = repo_path('results', 'cyber_dynamics_1', 'tables')
    plots_dir = repo_path('results', 'cyber_dynamics_1', 'plots')
    reports_dir.mkdir(parents=True, exist_ok=True)
    tables_dir.mkdir(parents=True, exist_ok=True)
    plots_dir.mkdir(parents=True, exist_ok=True)
    write_json(reports_dir / f'unsw_multiscale_fusion_metrics{suffix}.json', results)
    csv_rows = []
    for name, metrics in results['fusion_results'].items():
        csv_rows.append({'strategy': name, **metrics})
    csv_path = tables_dir / f'unsw_multiscale_fusion_metrics{suffix}.csv'
    with csv_path.open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(csv_rows[0].keys()))
        writer.writeheader()
        writer.writerows(csv_rows)
    plot_path = plots_dir / f'unsw_multiscale_fusion_comparison{suffix}.png'
    _simple_bar_png(plot_path, [row['strategy'] for row in csv_rows], [row['auprc'] for row in csv_rows])
    print(json.dumps({'report_json': str(reports_dir / f'unsw_multiscale_fusion_metrics{suffix}.json'), 'report_csv': str(csv_path), 'plot': str(plot_path), 'strategies': list(strategies.keys())}, indent=2))
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--split-config', default=None)
    parser.add_argument('--report-suffix', default='')
    args = parser.parse_args()
    run(split_config_path=args.split_config, report_suffix=args.report_suffix)
