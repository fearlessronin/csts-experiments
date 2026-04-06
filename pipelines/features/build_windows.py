from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

import pyarrow.dataset as ds

from pipelines.common import dataset_paths, load_yaml, shannon_entropy, write_batch, write_json, close_writer


def _event_rows(events_path: Path) -> list[dict[str, Any]]:
    dataset = ds.dataset(events_path, format='parquet')
    rows = []
    for batch in dataset.to_batches(batch_size=50000):
        rows.extend(batch.to_pylist())
    return rows


def _attrs(event: dict[str, Any]) -> dict[str, Any]:
    return json.loads(event['attributes_json']) if event.get('attributes_json') else {}


def build_windows(config_path: str | Path, windows_config_path: str | Path) -> dict[str, Any]:
    config = load_yaml(config_path)
    windows_cfg = load_yaml(windows_config_path)
    paths = dataset_paths(config)
    events_path = paths.csts_root / 'events' / 'events.parquet'
    events = _event_rows(events_path)
    windows_dir = paths.derived_root / 'windows'
    report_dir = paths.artifacts_root / 'reports'
    windows_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)

    enriched = []
    for event in events:
        attrs = _attrs(event)
        enriched.append({
            'event_id': event['event_id'],
            'event_order': int(attrs.get('event_order') or 0),
            'binary_label': int(attrs.get('binary_label') or 0),
            'attack_category': attrs.get('attack_category') or 'benign',
            'srcip': attrs.get('srcip') or '-',
            'dstip': attrs.get('dstip') or '-',
            'service': attrs.get('service_class') or attrs.get('service') or '-',
            'protocol': attrs.get('protocol') or '-',
            'src_bytes': float(attrs.get('src_bytes') or 0.0),
            'dst_bytes': float(attrs.get('dst_bytes') or 0.0),
        })
    enriched.sort(key=lambda row: (row['event_order'], row['event_id']))
    if not enriched:
        raise ValueError('No events available for window construction')

    rows = []
    deltas = list(windows_cfg['windowing']['deltas_seconds'])
    for delta in deltas:
        stride = max(1, int(delta * float(windows_cfg['windowing'].get('stride_fraction', 0.5))))
        start = enriched[0]['event_order']
        end = enriched[-1]['event_order']
        left = 0
        right = 0
        window_start = start
        while window_start <= end:
            window_end = window_start + delta
            while left < len(enriched) and enriched[left]['event_order'] < window_start:
                left += 1
            if right < left:
                right = left
            while right < len(enriched) and enriched[right]['event_order'] <= window_end:
                right += 1
            current = enriched[left:right]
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
                row = {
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
                rows.append(row)
            window_start += stride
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
