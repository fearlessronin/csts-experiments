from __future__ import annotations

import argparse
import json
from pathlib import Path

import pyarrow.dataset as ds

from pipelines.common import dataset_paths, load_yaml, write_batch, write_json, close_writer


def build_transition_pairs(config_path: str | Path, windows_config_path: str | Path) -> dict[str, object]:
    config = load_yaml(config_path)
    _ = load_yaml(windows_config_path)
    paths = dataset_paths(config)
    windows_path = paths.derived_root / 'windows' / 'windows.parquet'
    macrostates_path = paths.derived_root / 'macrostates' / 'macrostates.parquet'
    dataset = ds.dataset(windows_path, format='parquet')
    rows = []
    for batch in dataset.to_batches(batch_size=50000):
        rows.extend(batch.to_pylist())
    rows.sort(key=lambda row: (int(row['scale_seconds']), int(row['window_start_order']), row['window_id']))
    pairs = []
    for idx in range(len(rows) - 1):
        current = rows[idx]
        nxt = rows[idx + 1]
        if int(current['scale_seconds']) != int(nxt['scale_seconds']):
            continue
        pairs.append({
            'pair_id': f"pair::{current['window_id']}::{nxt['window_id']}",
            'scale_seconds': int(current['scale_seconds']),
            'src_window_id': current['window_id'],
            'dst_window_id': nxt['window_id'],
            'src_binary_label': int(current['binary_label']),
            'dst_binary_label': int(nxt['binary_label']),
            'transition_anomalous': 1 if int(current['binary_label']) or int(nxt['binary_label']) else 0,
            'src_attack_category': current['primary_attack_category'],
            'dst_attack_category': nxt['primary_attack_category'],
        })
    out_dir = paths.derived_root / 'transition_pairs'
    out_dir.mkdir(parents=True, exist_ok=True)
    writer = write_batch(None, pairs, out_dir / 'transition_pairs.parquet')
    close_writer(writer)

    macro_inventory = []
    if macrostates_path.exists():
        macro_dataset = ds.dataset(macrostates_path, format='parquet')
        macro_inventory = macro_dataset.schema.names

    report = {
        'window_counts_by_scale': {
            str(scale): sum(1 for row in rows if int(row['scale_seconds']) == scale)
            for scale in sorted({int(row['scale_seconds']) for row in rows})
        },
        'label_distribution_by_scale': {
            str(scale): {
                'benign': sum(1 for row in rows if int(row['scale_seconds']) == scale and int(row['binary_label']) == 0),
                'malicious': sum(1 for row in rows if int(row['scale_seconds']) == scale and int(row['binary_label']) == 1),
            }
            for scale in sorted({int(row['scale_seconds']) for row in rows})
        },
        'macrostate_feature_inventory': sorted([name for name in macro_inventory if name not in {'window_id', 'scale_seconds', 'binary_label', 'primary_attack_category'}]),
        'transition_pair_counts': {
            str(scale): sum(1 for pair in pairs if int(pair['scale_seconds']) == scale)
            for scale in sorted({int(row['scale_seconds']) for row in rows})
        },
        'output_path': str(out_dir / 'transition_pairs.parquet'),
    }
    write_json(paths.artifacts_root / 'reports' / 'transition_pairs_report.json', {'transition_pair_counts': report['transition_pair_counts'], 'output_path': report['output_path']})
    write_json(paths.artifacts_root / 'reports' / 'derived_report.json', report)
    print(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    parser.add_argument('--windows', required=True)
    args = parser.parse_args()
    build_transition_pairs(args.config, args.windows)
