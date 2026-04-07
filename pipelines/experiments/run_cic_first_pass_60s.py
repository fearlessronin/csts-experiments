from __future__ import annotations

"""Run a minimal first-pass CIC-IDS2017 experiment suite at 60s only."""

import argparse
import csv
import json
import struct
import zlib
from pathlib import Path

import numpy as np
import pyarrow.compute as pc
import pyarrow.dataset as ds
from sklearn.decomposition import PCA
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, f1_score, precision_recall_curve, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import OneClassSVM

from pipelines.common import repo_path, write_json
from pipelines.experiments.split_utils import choose_viable_split, load_split_config

SEED = 7
TARGET_SCALE = 60
ENTROPY_COLUMNS = [
    'disorder_shannon_src',
    'disorder_shannon_dst',
    'disorder_shannon_service',
    'disorder_shannon_protocol',
    'disorder_shannon_byte_bin',
]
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
EXCLUDE_COLUMNS = {'window_id', 'scale_seconds', 'binary_label', 'primary_attack_category', 'window_start_order'}


def _metrics(y_true: np.ndarray, scores: np.ndarray, threshold: float = 0.5) -> dict[str, float]:
    precision, recall, thresholds = precision_recall_curve(y_true, scores)
    f1_curve = np.divide(2 * precision * recall, precision + recall, out=np.zeros_like(precision), where=(precision + recall) > 0)
    idx = int(np.nanargmax(f1_curve))
    best_threshold = float(thresholds[max(idx - 1, 0)]) if len(thresholds) else 0.5
    preds = (scores >= threshold).astype(int)
    return {
        'auroc': float(roc_auc_score(y_true, scores)),
        'auprc': float(average_precision_score(y_true, scores)),
        'f1_at_0_5': float(f1_score(y_true, preds, zero_division=0)),
        'best_f1': float(np.nanmax(f1_curve)),
        'best_threshold': best_threshold,
        'precision': float(precision_score(y_true, preds, zero_division=0)),
        'recall': float(recall_score(y_true, preds, zero_division=0)),
    }


def _simple_bar_png(path: Path, labels: list[str], values: list[float]) -> None:
    width, height = 1000, 540
    image = np.full((height, width, 3), 255, dtype=np.uint8)
    image[60:62, 80:920] = 0
    image[60:460, 78:80] = 0
    max_val = max(values) if values else 1.0
    bar_width = 110
    gap = 40
    start_x = 120
    for idx, value in enumerate(values):
        x0 = start_x + idx * (bar_width + gap)
        x1 = x0 + bar_width
        bar_h = int((value / max_val) * 320) if max_val > 0 else 0
        y0 = 460 - bar_h
        image[y0:460, x0:x1] = np.array([41, 128, 185], dtype=np.uint8)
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


def _scatter_png(path: Path, points: np.ndarray, labels: np.ndarray) -> None:
    width, height = 800, 600
    image = np.full((height, width, 3), 255, dtype=np.uint8)
    if len(points) == 0:
        path.write_bytes(b'')
        return
    mins = points.min(axis=0)
    maxs = points.max(axis=0)
    spans = np.where((maxs - mins) == 0.0, 1.0, (maxs - mins))
    norm = (points - mins) / spans
    xs = 80 + (norm[:, 0] * 640).astype(int)
    ys = 520 - (norm[:, 1] * 440).astype(int)
    for x, y, label in zip(xs, ys, labels):
        color = np.array([220, 80, 80], dtype=np.uint8) if int(label) == 1 else np.array([80, 120, 220], dtype=np.uint8)
        image[max(0, y - 2):min(height, y + 3), max(0, x - 2):min(width, x + 3)] = color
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


def _rows_to_matrix(rows: list[dict], feature_cols: list[str]) -> np.ndarray:
    return np.asarray([[0.0 if row.get(col) is None else float(row[col]) for col in feature_cols] for row in rows], dtype=float)


def _feature_columns(sample_row: dict, families: list[str] | None = None) -> list[str]:
    if families is None:
        return [col for col in sample_row.keys() if col not in EXCLUDE_COLUMNS]
    prefixes = tuple(prefix for family in families for prefix in FAMILY_PREFIXES[family])
    return [col for col in sample_row.keys() if col not in EXCLUDE_COLUMNS and col.startswith(prefixes)]


def _stable_columns(x_train: np.ndarray, cols: list[str]) -> tuple[np.ndarray, list[str], list[str]]:
    keep = np.std(x_train, axis=0) > 0.0
    kept = [col for col, flag in zip(cols, keep) if flag]
    dropped = [col for col, flag in zip(cols, keep) if not flag]
    return keep, kept, dropped


def _load_records() -> list[dict]:
    macro_path = repo_path('data', 'derived', 'cic_ids2017', 'macrostates', 'macrostates.parquet')
    patch_path = repo_path('data', 'derived', 'cic_ids2017', 'macrostates', 'macrostates_60s_deviation_patch.parquet')
    windows_path = repo_path('data', 'derived', 'cic_ids2017', 'windows', 'windows.parquet')

    macro = ds.dataset(macro_path, format='parquet').to_table(filter=pc.equal(ds.field('scale_seconds'), TARGET_SCALE)).to_pylist()
    patch = ds.dataset(patch_path, format='parquet').to_table(filter=pc.equal(ds.field('scale_seconds'), TARGET_SCALE)).to_pylist()
    windows = ds.dataset(windows_path, format='parquet').to_table(
        columns=['window_id', 'window_start_order'],
        filter=pc.equal(ds.field('scale_seconds'), TARGET_SCALE),
    ).to_pylist()

    patch_by_id = {row['window_id']: row for row in patch}
    order_by_id = {row['window_id']: int(row['window_start_order']) for row in windows}
    records = []
    for row in macro:
        merged = dict(row)
        merged['window_start_order'] = order_by_id[row['window_id']]
        merged.update({
            'deviation_js_to_benign_baseline': patch_by_id[row['window_id']]['deviation_js_to_benign_baseline'],
            'deviation_scalar_zscore': patch_by_id[row['window_id']]['deviation_scalar_zscore'],
        })
        records.append(merged)
    records.sort(key=lambda item: item['window_start_order'])
    return records


def _split(records: list[dict], split_config_path: str | Path):
    config = load_split_config(split_config_path)
    train, test, manifest = choose_viable_split(records, config, TARGET_SCALE)
    split_meta = {
        'split_strategy': manifest.split_strategy,
        'viable': manifest.viable,
        'train_benign_count': manifest.train_benign_count,
        'train_malicious_count': manifest.train_malicious_count,
        'test_benign_count': manifest.test_benign_count,
        'test_malicious_count': manifest.test_malicious_count,
    }
    return train, test, split_meta


def _entropy_threshold(train_benign: list[dict], test: list[dict]) -> tuple[np.ndarray, float]:
    train_entropy = _rows_to_matrix(train_benign, ENTROPY_COLUMNS)
    test_entropy = _rows_to_matrix(test, ENTROPY_COLUMNS)
    means = train_entropy.mean(axis=0)
    stds = np.where(train_entropy.std(axis=0) == 0.0, 1.0, train_entropy.std(axis=0))
    train_scores = np.clip((train_entropy - means) / stds, 0.0, None).mean(axis=1)
    test_scores = np.clip((test_entropy - means) / stds, 0.0, None).mean(axis=1)
    threshold = float(np.percentile(train_scores, 95))
    return test_scores, threshold


def run(split_config_path: str | Path) -> dict:
    records = _load_records()
    train, test, split_meta = _split(records, split_config_path)
    train_benign = [row for row in train if int(row['binary_label']) == 0]
    y_train = np.asarray([int(row['binary_label']) for row in train], dtype=int)
    y_test = np.asarray([int(row['binary_label']) for row in test], dtype=int)

    feature_cols = _feature_columns(records[0])
    entropy_scores, entropy_threshold = _entropy_threshold(train_benign, test)

    baseline_results = {}
    baseline_results['entropy_threshold'] = {
        **_metrics(y_test, entropy_scores, threshold=entropy_threshold),
        'threshold_source': '95th_percentile_train_benign',
    }

    model = Pipeline([('scaler', StandardScaler()), ('clf', LogisticRegression(max_iter=200, random_state=SEED))])
    x_train_entropy = _rows_to_matrix(train, ENTROPY_COLUMNS)
    x_test_entropy = _rows_to_matrix(test, ENTROPY_COLUMNS)
    model.fit(x_train_entropy, y_train)
    baseline_results['entropy_vector_logreg'] = _metrics(y_test, model.predict_proba(x_test_entropy)[:, 1])

    x_train_benign = _rows_to_matrix(train_benign, feature_cols)
    x_test = _rows_to_matrix(test, feature_cols)
    iso = Pipeline([('scaler', StandardScaler()), ('iso', IsolationForest(random_state=SEED, contamination='auto', n_estimators=200))])
    iso.fit(x_train_benign)
    iso_scores = -iso.named_steps['iso'].score_samples(iso.named_steps['scaler'].transform(x_test))
    baseline_results['isolation_forest'] = _metrics(y_test, iso_scores)

    ocsvm = Pipeline([('scaler', StandardScaler()), ('ocsvm', OneClassSVM(kernel='rbf', nu=0.1, gamma='scale'))])
    ocsvm.fit(x_train_benign)
    ocsvm_scores = -ocsvm.named_steps['ocsvm'].score_samples(ocsvm.named_steps['scaler'].transform(x_test))
    baseline_results['one_class_svm'] = _metrics(y_test, ocsvm_scores)

    ablation_results = {}
    for stage, families in ABLATIONS.items():
        cols = _feature_columns(records[0], families=families)
        x_train = _rows_to_matrix(train, cols)
        x_test = _rows_to_matrix(test, cols)
        keep_mask, kept_cols, dropped_cols = _stable_columns(x_train, cols)
        x_train = x_train[:, keep_mask]
        x_test_stage = x_test[:, keep_mask]
        stage_model = Pipeline([('scaler', StandardScaler()), ('clf', LogisticRegression(max_iter=300, random_state=SEED))])
        stage_model.fit(x_train, y_train)
        stage_scores = stage_model.predict_proba(x_test_stage)[:, 1]
        ablation_results[stage] = {
            **_metrics(y_test, stage_scores),
            'families': families,
            'input_column_count': len(cols),
            'used_column_count': len(kept_cols),
            'dropped_constant_columns': dropped_cols,
        }

    best_baseline = max(baseline_results.items(), key=lambda kv: kv[1]['auprc'])
    best_ablation = max(ablation_results.items(), key=lambda kv: kv[1]['auprc'])

    pca_cols = _feature_columns(records[0], families=ABLATIONS['full_A_H_S_V_P_D'])
    x_train_full = _rows_to_matrix(train, pca_cols)
    keep_mask, kept_cols, _ = _stable_columns(x_train_full, pca_cols)
    x_full = _rows_to_matrix(records, pca_cols)[:, keep_mask]
    pca = PCA(n_components=2, random_state=SEED)
    points = pca.fit_transform(StandardScaler().fit_transform(x_full))
    labels = np.asarray([int(row['binary_label']) for row in records], dtype=int)

    report = {
        'config': {
            'dataset': 'cic_ids2017',
            'scale_seconds': TARGET_SCALE,
            'split_config': str(split_config_path),
            'split_meta': split_meta,
            'transition_run': False,
            'transition_note': 'Skipped in the fast first pass to keep runtime bounded.',
            'deviation_patch': str(repo_path('data', 'derived', 'cic_ids2017', 'macrostates', 'macrostates_60s_deviation_patch.parquet')),
        },
        'baselines': baseline_results,
        'ablations': ablation_results,
        'best_baseline': {'model': best_baseline[0], **best_baseline[1]},
        'best_ablation': {'stage': best_ablation[0], **best_ablation[1]},
        'geometry': {
            'pca_explained_variance_ratio': pca.explained_variance_ratio_.tolist(),
        },
    }

    reports_dir = repo_path('data', 'artifacts', 'cic_ids2017', 'reports')
    tables_dir = repo_path('results', 'cyber_dynamics_1', 'tables')
    plots_dir = repo_path('results', 'cyber_dynamics_1', 'plots')
    reports_dir.mkdir(parents=True, exist_ok=True)
    tables_dir.mkdir(parents=True, exist_ok=True)
    plots_dir.mkdir(parents=True, exist_ok=True)

    json_path = reports_dir / 'cic_first_pass_60s_metrics.json'
    csv_path = tables_dir / 'cic_first_pass_60s_metrics.csv'
    ablation_plot_path = plots_dir / 'cic_ablation_60s.png'
    pca_plot_path = plots_dir / 'cic_macrostate_pca_60s.png'
    write_json(json_path, report)

    csv_rows = []
    for model_name, metrics in baseline_results.items():
        csv_rows.append({'group': 'baseline', 'name': model_name, **metrics})
    for stage_name, metrics in ablation_results.items():
        csv_rows.append({'group': 'ablation', 'name': stage_name, **metrics})
    with csv_path.open('w', newline='', encoding='utf-8') as handle:
        fieldnames = sorted({key for row in csv_rows for key in row.keys()})
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(csv_rows)

    _simple_bar_png(ablation_plot_path, list(ablation_results.keys()), [ablation_results[name]['auprc'] for name in ablation_results])
    _scatter_png(pca_plot_path, points, labels)

    print(json.dumps({
        'report_json': str(json_path),
        'report_csv': str(csv_path),
        'plots': [str(ablation_plot_path), str(pca_plot_path)],
        'best_baseline': report['best_baseline'],
        'best_ablation': report['best_ablation'],
    }, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--split-config', default='configs/models/cic_eval_split.yaml')
    args = parser.parse_args()
    run(args.split_config)
