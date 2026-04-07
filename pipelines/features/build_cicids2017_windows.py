from __future__ import annotations

"""Build CIC-IDS2017 windows directly from normalized flow rows."""

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

import pyarrow.dataset as ds

from pipelines.common import dataset_paths, load_yaml, shannon_entropy, write_batch, write_json, close_writer


def _load_events(normalized_path: Path) -> list[dict[str, Any]]:
    dataset = ds.dataset(normalized_path, format='parquet')
    rows: list[dict[str, Any]] = []
    for batch in dataset.to_batches(
        columns=[
            'event_order',
            'binary_label',
            'attack_category',
            'source_ip',
            'destination_ip',
            'destination_port',
            'protocol',
            'total_length_of_fwd_packets',
            'total_length_of_bwd_packets',
        ],
        batch_size=50000,
    ):
        for row in batch.to_pylist():
            if not row.get('source_ip') or not row.get('destination_ip'):
                continue
            rows.append(
                {
                    'event_order': int(row.get('event_order') or 0),
                    'binary_label': int(row.get('binary_label') or 0),
                    'attack_category': row.get('attack_category') or 'benign',
                    'srcip': row.get('source_ip') or '-',
                    'dstip': row.get('destination_ip') or '-',
                    'service': str(int(row.get('destination_port') or 0)) if row.get('destination_port') is not None else '-',
                    'protocol': str(int(row.get('protocol') or 0)) if row.get('protocol') is not None else '-',
                    'src_bytes': float(row.get('total_length_of_fwd_packets') or 0.0),
                    'dst_bytes': float(row.get('total_length_of_bwd_packets') or 0.0),
                }
            )
        print(json.dumps({'status': 'loading_events', 'rows_loaded': len(rows)}, indent=2))
    rows.sort(key=lambda row: row['event_order'])
    return rows


def build_windows(config_path: str | Path, windows_config_path: str | Path) -> dict[str, Any]:
    config = load_yaml(config_path)
    windows_cfg = load_yaml(windows_config_path)
    paths = dataset_paths(config)
    normalized_path = paths.normalized_root / 'normalized_full.parquet'
    events = _load_events(normalized_path)
    if not events:
        raise ValueError('No CIC events available for window construction')

    windows_dir = paths.derived_root / 'windows'
    report_dir = paths.artifacts_root / 'reports'
    windows_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    deltas = list(windows_cfg['windowing']['deltas_seconds'])
    for delta in deltas:
        stride = max(1, int(delta * float(windows_cfg['windowing'].get('stride_fraction', 0.5))))
        start = events[0]['event_order']
        end = events[-1]['event_order']
        left = 0
        right = 0
        window_start = start
        built = 0
        while window_start <= end:
            window_end = window_start + delta
            while left < len(events) and events[left]['event_order'] < window_start:
                left += 1
            if right < left:
                right = left
            while right < len(events) and events[right]['event_order'] <= window_end:
                right += 1
            current = events[left:right]
            if current:
                srcs = [row['srcip'] for row in current]
                dsts = [row['dstip'] for row in current]
                services = [row['service'] for row in current]
                protocols = [row['protocol'] for row in current]
                pair_counts = Counter((row['srcip'], row['dstip']) for row in current)
                malicious = sum(row['binary_label'] for row in current)
                benign = len(current) - malicious
                byte_bins = [str(int((row['src_bytes'] + row['dst_bytes']) // 1000)) for row in current]
                repeated_pairs = sum(1 for count in pair_counts.values() if count > 1)
                total_edges = len(pair_counts)
                unique_src = len(set(srcs))
                unique_dst = len(set(dsts))
                density_den = max(1, unique_src * unique_dst)
                service_counter = Counter(services)
                rows.append(
                    {
                        'window_id': f'window::{delta}::{window_start}',
                        'scale_seconds': delta,
                        'window_start_order': window_start,
                        'window_end_order': window_end,
                        'event_count': len(current),
                        'binary_label': 1 if malicious > 0 else 0,
                        'malicious_event_count': malicious,
                        'benign_event_count': benign,
                        'malicious_fraction': malicious / float(len(current)),
                        'attack_categories_json': json.dumps(sorted({r['attack_category'] for r in current})),
                        'primary_attack_category': next((name for name, _ in Counter(r['attack_category'] for r in current).most_common() if name and name != 'benign'), 'benign'),
                        'total_flows': len(current),
                        'total_src_bytes': sum(r['src_bytes'] for r in current),
                        'total_dst_bytes': sum(r['dst_bytes'] for r in current),
                        'unique_src_count': unique_src,
                        'unique_dst_count': unique_dst,
                        'unique_service_count': len(set(services)),
                        'shannon_src': shannon_entropy(srcs),
                        'shannon_dst': shannon_entropy(dsts),
                        'shannon_service': shannon_entropy(services),
                        'shannon_protocol': shannon_entropy(protocols),
                        'shannon_byte_bin': shannon_entropy(byte_bins),
                        'graph_density': total_edges / float(density_den),
                        'src_degree_concentration': max(Counter(srcs).values()) / float(len(current) or 1),
                        'dst_degree_concentration': max(Counter(dsts).values()) / float(len(current) or 1),
                        'repeated_pair_ratio': repeated_pairs / float(total_edges or 1),
                        'subwindow_flow_burstiness': max(Counter(r['event_order'] // max(1, delta // 5 or 1) for r in current).values()) / float(len(current)),
                        'subwindow_byte_variance': 0.0 if len(current) < 2 else sum(((r['src_bytes'] + r['dst_bytes']) - ((sum(x['src_bytes'] + x['dst_bytes'] for x in current)) / len(current))) ** 2 for r in current) / len(current),
                        'recurring_src_dst_ratio': sum(1 for count in pair_counts.values() if count > 1) / float(len(pair_counts) or 1),
                        'service_distribution_json': json.dumps(service_counter, sort_keys=True),
                    }
                )
                built += 1
            window_start += stride
            if built and built % 25000 == 0:
                print(json.dumps({'status': 'building_windows', 'scale_seconds': delta, 'windows_built_for_scale': built, 'rows_total': len(rows)}, indent=2))

    writer = write_batch(None, rows, windows_dir / 'windows.parquet')
    close_writer(writer)
    report = {
        'window_counts_by_scale': {str(delta): sum(1 for row in rows if row['scale_seconds'] == delta) for delta in deltas},
        'label_distribution_by_scale': {
            str(delta): {
                'benign': sum(1 for row in rows if row['scale_seconds'] == delta and row['binary_label'] == 0),
                'malicious': sum(1 for row in rows if row['scale_seconds'] == delta and row['binary_label'] == 1),
            }
            for delta in deltas
        },
        'output_path': str(windows_dir / 'windows.parquet'),
    }
    write_json(report_dir / 'windows_report.json', report)
    print(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    parser.add_argument('--windows', required=True)
    args = parser.parse_args()
    build_windows(args.config, args.windows)
