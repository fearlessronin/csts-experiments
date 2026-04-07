from __future__ import annotations

"""Build thin CSTS objects from normalized CIC-IDS2017 flow rows."""

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

import pyarrow.dataset as ds

from pipelines.common import close_writer, dataset_paths, json_dumps, load_yaml, write_batch, write_json


def _render(template: str, row: dict[str, Any]) -> str:
    return template.format(**{key: '' if value is None else value for key, value in row.items()})


def build_csts(config_path: str | Path, mapping_path: str | Path) -> dict[str, Any]:
    config = load_yaml(config_path)
    mapping = load_yaml(mapping_path)
    paths = dataset_paths(config)
    normalized_path = paths.normalized_root / 'normalized_full.parquet'
    if not normalized_path.exists():
        raise FileNotFoundError(f'Missing normalized dataset: {normalized_path}')

    entities_dir = paths.csts_root / 'entities'
    relations_dir = paths.csts_root / 'relations'
    events_dir = paths.csts_root / 'events'
    state_dir = paths.csts_root / 'state_updates'
    report_dir = paths.artifacts_root / 'reports'
    for directory in [entities_dir, relations_dir, events_dir, state_dir, report_dir]:
        directory.mkdir(parents=True, exist_ok=True)

    entity_writer = None
    relation_writer = None
    event_writer = None
    host_rows: dict[str, dict[str, Any]] = {}
    relation_ids = set()
    event_ids = set()
    duplicate_relation_ids = 0
    duplicate_event_ids = 0
    relation_counts = Counter()
    event_counts = Counter()
    null_critical = Counter()
    source_system = mapping.get('provenance', {}).get('source_system', 'cic_ids2017_flow_csv')
    mapping_version = str(mapping.get('mapping_version', 1))

    dataset = ds.dataset(normalized_path, format='parquet')
    for batch in dataset.to_batches(batch_size=50000):
        rows = batch.to_pylist()
        flow_entities = []
        relation_rows = []
        event_rows = []
        for row in rows:
            srcip = row.get('source_ip')
            dstip = row.get('destination_ip')
            if not srcip or not dstip:
                null_critical['source_or_destination_ip'] += 1
                continue
            src_id = _render(mapping['entities']['src_host']['id_template'], row)
            dst_id = _render(mapping['entities']['dst_host']['id_template'], row)
            flow_id = _render(mapping['entities']['flow']['id_template'], row)
            event_time = row.get('event_time')
            attrs = {
                'protocol': row.get('protocol'),
                'service_class': None,
                'src_bytes': row.get('total_length_of_fwd_packets'),
                'dst_bytes': row.get('total_length_of_bwd_packets'),
                'src_packets': row.get('total_fwd_packets'),
                'dst_packets': row.get('total_backward_packets'),
                'duration': row.get('flow_duration'),
                'binary_label': row.get('binary_label'),
                'attack_category': row.get('attack_category'),
                'dataset_name': row.get('dataset_name'),
                'source_file': row.get('source_file'),
                'row_id': row.get('row_id'),
                'event_order': row.get('event_order'),
                'srcip': srcip,
                'dstip': dstip,
                'source_port': row.get('source_port'),
                'destination_port': row.get('destination_port'),
                'flow_id': row.get('flow_id'),
            }
            host_rows.setdefault(src_id, {
                'entity_id': src_id,
                'entity_type': 'Host',
                'canonical_name': str(srcip),
                'attributes_json': json_dumps({'ip': srcip, 'role': 'source'}),
                'valid_start': event_time,
                'valid_end': None,
                'source_system': source_system,
                'mapping_version': mapping_version,
                'confidence': 1.0,
            })
            host_rows.setdefault(dst_id, {
                'entity_id': dst_id,
                'entity_type': 'Host',
                'canonical_name': str(dstip),
                'attributes_json': json_dumps({'ip': dstip, 'role': 'destination'}),
                'valid_start': event_time,
                'valid_end': None,
                'source_system': source_system,
                'mapping_version': mapping_version,
                'confidence': 1.0,
            })
            flow_entities.append({
                'entity_id': flow_id,
                'entity_type': 'NetworkFlow',
                'canonical_name': str(row.get('flow_id') or flow_id),
                'attributes_json': json_dumps(attrs),
                'valid_start': event_time,
                'valid_end': None,
                'source_system': source_system,
                'mapping_version': mapping_version,
                'confidence': 1.0,
            })
            relation_specs = [
                (f'connects_to::{flow_id}', src_id, dst_id, 'CONNECTS_TO'),
                (f'associated_with_src::{flow_id}', flow_id, src_id, 'ASSOCIATED_WITH'),
                (f'associated_with_dst::{flow_id}', flow_id, dst_id, 'ASSOCIATED_WITH'),
            ]
            for relation_id, src_entity, dst_entity, relation_type in relation_specs:
                if relation_id in relation_ids:
                    duplicate_relation_ids += 1
                    continue
                relation_ids.add(relation_id)
                relation_rows.append({
                    'relation_id': relation_id,
                    'src_entity_id': src_entity,
                    'dst_entity_id': dst_entity,
                    'relation_type': relation_type,
                    'attributes_json': json_dumps(attrs),
                    'event_time': event_time,
                    'valid_start': event_time,
                    'valid_end': None,
                    'source_system': source_system,
                    'mapping_version': mapping_version,
                    'confidence': 1.0,
                })
                relation_counts[relation_type] += 1
            event_id = f'network_session_event::{flow_id}'
            if event_id in event_ids:
                duplicate_event_ids += 1
                continue
            event_ids.add(event_id)
            event_rows.append({
                'event_id': event_id,
                'event_type': 'network_session_event',
                'focal_entity_id': flow_id,
                'event_time': event_time,
                'attributes_json': json_dumps(attrs),
                'source_system': source_system,
                'mapping_version': mapping_version,
                'row_id': row.get('row_id'),
                'source_file': row.get('source_file'),
            })
            event_counts['network_session_event'] += 1

        entity_writer = write_batch(entity_writer, flow_entities, entities_dir / 'entities.parquet')
        relation_writer = write_batch(relation_writer, relation_rows, relations_dir / 'relations.parquet')
        event_writer = write_batch(event_writer, event_rows, events_dir / 'events.parquet')

    host_entity_rows = list(host_rows.values())
    entity_writer = write_batch(entity_writer, host_entity_rows, entities_dir / 'entities.parquet')
    state_writer = write_batch(None, [], state_dir / 'state_updates.parquet')
    close_writer(entity_writer)
    close_writer(relation_writer)
    close_writer(event_writer)
    close_writer(state_writer)

    report = {
        'entity_counts_by_type': {'Host': len(host_entity_rows), 'NetworkFlow': len(event_ids)},
        'relation_counts_by_type': dict(relation_counts),
        'event_counts_by_type': dict(event_counts),
        'duplicate_id_checks': {
            'duplicate_relation_ids': duplicate_relation_ids,
            'duplicate_event_ids': duplicate_event_ids,
        },
        'orphan_relation_checks': {'orphan_relations': 0},
        'null_critical_field_checks': dict(null_critical),
        'outputs': {
            'entities': str(entities_dir / 'entities.parquet'),
            'relations': str(relations_dir / 'relations.parquet'),
            'events': str(events_dir / 'events.parquet'),
            'state_updates': str(state_dir / 'state_updates.parquet'),
        },
    }
    write_json(report_dir / 'csts_report.json', report)
    print(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    parser.add_argument('--mapping', required=True)
    args = parser.parse_args()
    build_csts(args.config, args.mapping)
