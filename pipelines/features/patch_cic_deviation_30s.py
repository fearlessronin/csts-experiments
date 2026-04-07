from __future__ import annotations

"""Patch CIC 30s macrostates with a fast benign-baseline deviation feature."""

import argparse
import json
import math
import time

import pyarrow.dataset as ds

from pipelines.common import close_writer, repo_path, write_batch, write_json
from pipelines.experiments.split_utils import choose_viable_split, load_split_config

TARGET_SCALE = 30
FEATURE_COLUMNS = [
    'disorder_shannon_protocol',
    'disorder_shannon_byte_bin',
    'activity_unique_service_count',
    'structure_graph_density',
    'structure_repeated_pair_ratio',
    'volatility_subwindow_byte_variance',
]


def run(split_config_path: str) -> dict:
    started = time.perf_counter()
    reports_dir = repo_path('data', 'artifacts', 'cic_ids2017', 'reports')
    macro_dir = repo_path('data', 'derived', 'cic_ids2017', 'macrostates')
    macro_path = macro_dir / 'macrostates.parquet'
    dataset = ds.dataset(macro_path, format='parquet')
    rows = dataset.to_table(
        columns=['window_id', 'scale_seconds', 'binary_label'] + FEATURE_COLUMNS,
        filter=ds.field('scale_seconds') == TARGET_SCALE,
    ).to_pylist()
    for index, row in enumerate(rows, start=1):
        row['window_start_order'] = index
    print(json.dumps({'status': 'loaded_macro_rows', 'scale_seconds': TARGET_SCALE, 'rows_loaded': len(rows)}, indent=2))

    split_config = load_split_config(split_config_path)
    train_rows, test_rows, manifest = choose_viable_split(rows, split_config, TARGET_SCALE)
    benign_train = [row for row in train_rows if int(row['binary_label']) == 0]

    means = {}
    stds = {}
    for column in FEATURE_COLUMNS:
        values = [float(row.get(column) or 0.0) for row in benign_train]
        mean = sum(values) / float(len(values) or 1)
        variance = sum((value - mean) ** 2 for value in values) / float(len(values) or 1)
        means[column] = mean
        stds[column] = math.sqrt(max(variance, 1e-12))

    output_path = macro_dir / 'macrostates_30s_deviation_patch.parquet'
    if output_path.exists():
        output_path.unlink()

    writer = None
    total_rows = 0
    chunk_size = 20000
    for start_index in range(0, len(rows), chunk_size):
        chunk = rows[start_index:start_index + chunk_size]
        patched_rows = []
        for row in chunk:
            z_values = []
            for column in FEATURE_COLUMNS:
                value = float(row.get(column) or 0.0)
                z_values.append(abs((value - means[column]) / stds[column]))
            deviation_score = sum(z_values) / float(len(z_values) or 1)
            patched_rows.append({
                'window_id': row['window_id'],
                'scale_seconds': TARGET_SCALE,
                'deviation_scalar_zscore': deviation_score,
                'deviation_js_to_benign_baseline': deviation_score,
            })
        writer = write_batch(writer, patched_rows, output_path)
        total_rows += len(patched_rows)
        print(json.dumps({'status': 'patching_deviation_sidecar', 'scale_seconds': TARGET_SCALE, 'rows_written': total_rows}, indent=2))
    close_writer(writer)

    elapsed = time.perf_counter() - started
    report = {
        'deviation_method': 'train_benign_scalar_zscore_deviation',
        'scale_seconds': TARGET_SCALE,
        'train_split_manifest': {
            'split_strategy': manifest.split_strategy,
            'train_benign_count': manifest.train_benign_count,
            'train_malicious_count': manifest.train_malicious_count,
            'test_benign_count': manifest.test_benign_count,
            'test_malicious_count': manifest.test_malicious_count,
            'viable': manifest.viable,
        },
        'train_benign_window_count': len(benign_train),
        'feature_subset_used': FEATURE_COLUMNS,
        'columns_used': ['window_id', 'scale_seconds', 'binary_label'] + FEATURE_COLUMNS,
        'output_artifact_path': str(output_path),
        'runtime_seconds': elapsed,
        'approximation_caveat': 'Deviation is computed as the mean absolute z-score against a train-benign baseline over a small set of existing 30s macrostate features, then written as a sidecar patch keyed by window_id.',
    }
    write_json(reports_dir / 'cic_deviation_patch_30s_report.json', report)
    print(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--split-config', default='configs/models/cic_eval_split.yaml')
    args = parser.parse_args()
    run(args.split_config)
