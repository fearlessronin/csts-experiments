from __future__ import annotations

"""Run the first UNSW baseline models on derived macrostate features."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
import pyarrow.compute as pc
import pyarrow.dataset as ds
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, f1_score, precision_recall_curve, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import OneClassSVM

from pipelines.common import repo_path, write_json

SEED = 7
TARGET_SCALE = 60
ALL_SCALES = [30, 60, 300, 900]
ENTROPY_COLUMNS = [
    'disorder_shannon_src',
    'disorder_shannon_dst',
    'disorder_shannon_service',
    'disorder_shannon_protocol',
    'disorder_shannon_byte_bin',
]
EXCLUDE_COLUMNS = {'window_id', 'scale_seconds', 'binary_label', 'primary_attack_category', 'window_start_order'}


def _filter_table(path: Path, scale_seconds: int):
    dataset = ds.dataset(path, format='parquet')
    table = dataset.to_table(filter=pc.equal(ds.field('scale_seconds'), scale_seconds))
    return table


def _load_records(scale_seconds: int) -> list[dict]:
    windows = _filter_table(repo_path('data', 'derived', 'unsw_nb15', 'windows', 'windows.parquet'), scale_seconds)
    macro = _filter_table(repo_path('data', 'derived', 'unsw_nb15', 'macrostates', 'macrostates.parquet'), scale_seconds)
    windows_by_id = {row['window_id']: row for row in windows.select(['window_id', 'window_start_order']).to_pylist()}
    records = []
    for row in macro.to_pylist():
        merged = dict(row)
        merged['window_start_order'] = int(windows_by_id[row['window_id']]['window_start_order'])
        records.append(merged)
    records.sort(key=lambda item: item['window_start_order'])
    return records


def _split(records: list[dict]) -> tuple[list[dict], list[dict]]:
    split_idx = int(len(records) * 0.6)
    return records[:split_idx], records[split_idx:]


def _best_f1(y_true: np.ndarray, scores: np.ndarray) -> tuple[float, float]:
    precision, recall, thresholds = precision_recall_curve(y_true, scores)
    f1 = np.divide(2 * precision * recall, precision + recall, out=np.zeros_like(precision), where=(precision + recall) > 0)
    idx = int(np.nanargmax(f1))
    threshold = float(thresholds[max(idx - 1, 0)]) if len(thresholds) else 0.5
    return float(np.nanmax(f1)), threshold


def _metrics(y_true: np.ndarray, scores: np.ndarray, threshold: float = 0.5) -> dict[str, float]:
    preds = (scores >= threshold).astype(int)
    best_f1, best_threshold = _best_f1(y_true, scores)
    return {
        'auroc': float(roc_auc_score(y_true, scores)),
        'auprc': float(average_precision_score(y_true, scores)),
        'f1_at_0_5': float(f1_score(y_true, preds, zero_division=0)),
        'best_f1': best_f1,
        'best_threshold': best_threshold,
        'precision': float(precision_score(y_true, preds, zero_division=0)),
        'recall': float(recall_score(y_true, preds, zero_division=0)),
    }


def _rows_to_matrix(rows: list[dict], feature_cols: list[str]) -> np.ndarray:
    return np.asarray([[0.0 if row[col] is None else float(row[col]) for col in feature_cols] for row in rows], dtype=float)


def _entropy_threshold(train_benign: list[dict], test: list[dict]) -> tuple[np.ndarray, float]:
    train_entropy = _rows_to_matrix(train_benign, ENTROPY_COLUMNS)
    test_entropy = _rows_to_matrix(test, ENTROPY_COLUMNS)
    means = train_entropy.mean(axis=0)
    stds = np.where(train_entropy.std(axis=0) == 0.0, 1.0, train_entropy.std(axis=0))
    train_scores = np.clip((train_entropy - means) / stds, 0.0, None).mean(axis=1)
    test_scores = np.clip((test_entropy - means) / stds, 0.0, None).mean(axis=1)
    threshold = float(np.percentile(train_scores, 95))
    return test_scores, threshold


def _entropy_vector_model(train: list[dict], test: list[dict]) -> np.ndarray:
    model = Pipeline([
        ('scaler', StandardScaler()),
        ('clf', LogisticRegression(max_iter=200, random_state=SEED)),
    ])
    x_train = _rows_to_matrix(train, ENTROPY_COLUMNS)
    y_train = np.asarray([int(row['binary_label']) for row in train], dtype=int)
    x_test = _rows_to_matrix(test, ENTROPY_COLUMNS)
    model.fit(x_train, y_train)
    return model.predict_proba(x_test)[:, 1]


def _aggregate_feature_columns(sample_row: dict) -> list[str]:
    return [col for col in sample_row.keys() if col not in EXCLUDE_COLUMNS]


def _fit_isolation_forest(train_benign: list[dict], test: list[dict], feature_cols: list[str]) -> np.ndarray:
    pipeline = Pipeline([
        ('scaler', StandardScaler()),
        ('iso', IsolationForest(random_state=SEED, contamination='auto', n_estimators=200)),
    ])
    x_train = _rows_to_matrix(train_benign, feature_cols)
    x_test = _rows_to_matrix(test, feature_cols)
    pipeline.fit(x_train)
    return -pipeline.named_steps['iso'].score_samples(pipeline.named_steps['scaler'].transform(x_test))


def _fit_ocsvm(train_benign: list[dict], test: list[dict], feature_cols: list[str]) -> np.ndarray:
    pipeline = Pipeline([
        ('scaler', StandardScaler()),
        ('ocsvm', OneClassSVM(kernel='rbf', nu=0.1, gamma='scale')),
    ])
    x_train = _rows_to_matrix(train_benign, feature_cols)
    x_test = _rows_to_matrix(test, feature_cols)
    pipeline.fit(x_train)
    return -pipeline.named_steps['ocsvm'].score_samples(pipeline.named_steps['scaler'].transform(x_test))


def run(scale_seconds: int = TARGET_SCALE) -> dict:
    records = _load_records(scale_seconds)
    train, test = _split(records)
    train_benign = [row for row in train if int(row['binary_label']) == 0]
    y_test = np.asarray([int(row['binary_label']) for row in test], dtype=int)
    feature_cols = _aggregate_feature_columns(records[0])

    entropy_scores, entropy_threshold = _entropy_threshold(train_benign, test)
    results = {
        'config': {
            'scale_seconds': scale_seconds,
            'split_strategy': 'chronological_60_40_by_window_start_order',
            'train_windows': int(len(train)),
            'test_windows': int(len(test)),
            'train_benign_windows': int(len(train_benign)),
            'test_malicious_windows': int((y_test == 1).sum()),
            'test_benign_windows': int((y_test == 0).sum()),
            'feature_columns': feature_cols,
            'entropy_columns': ENTROPY_COLUMNS,
        },
        'models': {},
    }

    results['models']['entropy_threshold'] = {
        **_metrics(y_test, entropy_scores, threshold=entropy_threshold),
        'threshold_source': '95th_percentile_train_benign',
    }
    results['models']['entropy_vector_logreg'] = _metrics(y_test, _entropy_vector_model(train, test))
    results['models']['isolation_forest'] = _metrics(y_test, _fit_isolation_forest(train_benign, test, feature_cols))
    results['models']['one_class_svm'] = _metrics(y_test, _fit_ocsvm(train_benign, test, feature_cols))

    reports_dir = repo_path('data', 'artifacts', 'unsw_nb15', 'reports')
    tables_dir = repo_path('results', 'cyber_dynamics_1', 'tables')
    reports_dir.mkdir(parents=True, exist_ok=True)
    tables_dir.mkdir(parents=True, exist_ok=True)

    write_json(reports_dir / 'unsw_baseline_metrics.json', results)

    csv_rows = []
    for model_name, metrics in results['models'].items():
        row = {'model': model_name}
        row.update(metrics)
        csv_rows.append(row)
    csv_path = tables_dir / 'unsw_baseline_metrics.csv'
    with csv_path.open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(csv_rows[0].keys()))
        writer.writeheader()
        writer.writerows(csv_rows)

    print(json.dumps({
        'report_json': str(reports_dir / 'unsw_baseline_metrics.json'),
        'report_csv': str(csv_path),
        'config': results['config'],
        'models': list(results['models'].keys()),
    }, indent=2))
    return results


def run_all_scales(scales: list[int] | None = None) -> dict:
    scales = scales or ALL_SCALES
    combined = {
        'config': {
            'scales': scales,
            'split_strategy': 'chronological_60_40_by_window_start_order',
            'entropy_columns': ENTROPY_COLUMNS,
        },
        'per_scale': {},
    }
    csv_rows = []
    for scale in scales:
        result = run(scale_seconds=scale)
        combined['per_scale'][str(scale)] = result
        for model_name, metrics in result['models'].items():
            row = {'scale_seconds': scale, 'model': model_name}
            row.update(metrics)
            csv_rows.append(row)

    reports_dir = repo_path('data', 'artifacts', 'unsw_nb15', 'reports')
    tables_dir = repo_path('results', 'cyber_dynamics_1', 'tables')
    write_json(reports_dir / 'unsw_baseline_metrics_all_scales.json', combined)
    csv_path = tables_dir / 'unsw_baseline_metrics_all_scales.csv'
    with csv_path.open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(csv_rows[0].keys()))
        writer.writeheader()
        writer.writerows(csv_rows)

    print(json.dumps({
        'report_json': str(reports_dir / 'unsw_baseline_metrics_all_scales.json'),
        'report_csv': str(csv_path),
        'scales': scales,
        'models': sorted({row['model'] for row in csv_rows}),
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
