from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import pyarrow.dataset as ds

from pipelines.common import dataset_paths, js_divergence, load_yaml, write_batch, write_json, close_writer


def compute_macrostates(config_path: str | Path, macrostate_path: str | Path) -> dict[str, object]:
    config = load_yaml(config_path)
    _ = load_yaml(macrostate_path)
    paths = dataset_paths(config)
    windows_path = paths.derived_root / 'windows' / 'windows.parquet'
    dataset = ds.dataset(windows_path, format='parquet')
    rows = []
    for batch in dataset.to_batches(batch_size=50000):
        rows.extend(batch.to_pylist())
    out_rows = []
    baselines: dict[int, Counter[str]] = {}
    for row in rows:
        scale = int(row['scale_seconds'])
        if int(row['binary_label']) == 0:
            baselines.setdefault(scale, Counter()).update(json.loads(row['service_distribution_json']))
    for row in rows:
        scale = int(row['scale_seconds'])
        service_counter = Counter(json.loads(row['service_distribution_json']))
        out_rows.append({
            'window_id': row['window_id'],
            'scale_seconds': scale,
            'binary_label': row['binary_label'],
            'primary_attack_category': row['primary_attack_category'],
            'activity_total_flows': row['total_flows'],
            'activity_total_src_bytes': row['total_src_bytes'],
            'activity_total_dst_bytes': row['total_dst_bytes'],
            'activity_unique_src_count': row['unique_src_count'],
            'activity_unique_dst_count': row['unique_dst_count'],
            'activity_unique_service_count': row['unique_service_count'],
            'disorder_shannon_src': row['shannon_src'],
            'disorder_shannon_dst': row['shannon_dst'],
            'disorder_shannon_service': row['shannon_service'],
            'disorder_shannon_protocol': row['shannon_protocol'],
            'disorder_shannon_byte_bin': row['shannon_byte_bin'],
            'structure_graph_density': row['graph_density'],
            'structure_src_degree_concentration': row['src_degree_concentration'],
            'structure_dst_degree_concentration': row['dst_degree_concentration'],
            'structure_repeated_pair_ratio': row['repeated_pair_ratio'],
            'volatility_subwindow_flow_burstiness': row['subwindow_flow_burstiness'],
            'volatility_subwindow_byte_variance': row['subwindow_byte_variance'],
            'persistence_recurring_src_dst_ratio': row['recurring_src_dst_ratio'],
            'deviation_js_to_benign_baseline': js_divergence(service_counter, baselines.get(scale, Counter())),
        })
    out_dir = paths.derived_root / 'macrostates'
    out_dir.mkdir(parents=True, exist_ok=True)
    writer = write_batch(None, out_rows, out_dir / 'macrostates.parquet')
    close_writer(writer)
    feature_inventory = sorted({key for row in out_rows for key in row.keys() if key not in {'window_id','scale_seconds','binary_label','primary_attack_category'}})
    report = {
        'macrostate_feature_inventory': feature_inventory,
        'window_count': len(out_rows),
        'output_path': str(out_dir / 'macrostates.parquet'),
    }
    write_json(paths.artifacts_root / 'reports' / 'macrostate_report.json', report)
    print(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    parser.add_argument('--macrostate', required=True)
    args = parser.parse_args()
    compute_macrostates(args.config, args.macrostate)
