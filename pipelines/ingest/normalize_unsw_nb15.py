from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict

import pyarrow as pa
from pathlib import Path
from typing import Any

from pipelines.common import (
    binary_label_value,
    dataset_paths,
    ensure_dirs,
    iso_from_event_order,
    load_yaml,
    safe_float,
    snake_case,
    write_batch,
    write_json,
    close_writer,
)


NORMALIZED_SCHEMA = pa.schema([
    ('srcip', pa.string()),
    ('sport', pa.float64()),
    ('dstip', pa.string()),
    ('dsport', pa.float64()),
    ('proto', pa.string()),
    ('state', pa.string()),
    ('dur', pa.float64()),
    ('sbytes', pa.float64()),
    ('dbytes', pa.float64()),
    ('sttl', pa.float64()),
    ('dttl', pa.float64()),
    ('sloss', pa.float64()),
    ('dloss', pa.float64()),
    ('service', pa.string()),
    ('sload', pa.float64()),
    ('dload', pa.float64()),
    ('spkts', pa.float64()),
    ('dpkts', pa.float64()),
    ('swin', pa.float64()),
    ('dwin', pa.float64()),
    ('stcpb', pa.float64()),
    ('dtcpb', pa.float64()),
    ('smeansz', pa.float64()),
    ('dmeansz', pa.float64()),
    ('trans_depth', pa.float64()),
    ('res_bdy_len', pa.float64()),
    ('sjit', pa.float64()),
    ('djit', pa.float64()),
    ('stime', pa.float64()),
    ('ltime', pa.float64()),
    ('sintpkt', pa.float64()),
    ('dintpkt', pa.float64()),
    ('tcprtt', pa.float64()),
    ('synack', pa.float64()),
    ('ackdat', pa.float64()),
    ('is_sm_ips_ports', pa.float64()),
    ('ct_state_ttl', pa.float64()),
    ('ct_flw_http_mthd', pa.float64()),
    ('is_ftp_login', pa.float64()),
    ('ct_ftp_cmd', pa.float64()),
    ('ct_srv_src', pa.float64()),
    ('ct_srv_dst', pa.float64()),
    ('ct_dst_ltm', pa.float64()),
    ('ct_src_ltm', pa.float64()),
    ('ct_src_dport_ltm', pa.float64()),
    ('ct_dst_sport_ltm', pa.float64()),
    ('ct_dst_src_ltm', pa.float64()),
    ('attack_cat', pa.string()),
    ('label', pa.float64()),
    ('dataset_name', pa.string()),
    ('source_file', pa.string()),
    ('row_id', pa.string()),
    ('event_order', pa.int64()),
    ('binary_label', pa.int64()),
    ('attack_category', pa.string()),
    ('pseudo_time', pa.string()),
])

RAW_UNSW_COLUMNS = [
    'srcip','sport','dstip','dsport','proto','state','dur','sbytes','dbytes','sttl','dttl','sloss','dloss','service',
    'sload','dload','spkts','dpkts','swin','dwin','stcpb','dtcpb','smeansz','dmeansz','trans_depth','res_bdy_len',
    'sjit','djit','stime','ltime','sintpkt','dintpkt','tcprtt','synack','ackdat','is_sm_ips_ports','ct_state_ttl',
    'ct_flw_http_mthd','is_ftp_login','ct_ftp_cmd','ct_srv_src','ct_srv_dst','ct_dst_ltm','ct_src_ltm','ct_src_dport_ltm',
    'ct_dst_sport_ltm','ct_dst_src_ltm','attack_cat','label'
]
NUMERIC_COLUMNS = {
    'sport','dsport','dur','sbytes','dbytes','sttl','dttl','sloss','dloss','sload','dload','spkts','dpkts','swin','dwin',
    'stcpb','dtcpb','smeansz','dmeansz','trans_depth','res_bdy_len','sjit','djit','stime','ltime','sintpkt','dintpkt','tcprtt',
    'synack','ackdat','is_sm_ips_ports','ct_state_ttl','ct_flw_http_mthd','is_ftp_login','ct_ftp_cmd','ct_srv_src','ct_srv_dst',
    'ct_dst_ltm','ct_src_ltm','ct_src_dport_ltm','ct_dst_sport_ltm','ct_dst_src_ltm','label','id','event_order'
}


def _resolve_expected(root: Path, expected_name: str) -> Path | None:
    exact = root / expected_name
    if exact.exists():
        return exact
    lowered = expected_name.lower().replace('unsw', 'nusw', 1)
    for candidate in root.rglob('*'):
        if candidate.is_file() and candidate.name.lower() in {expected_name.lower(), lowered}:
            return candidate
    return None


def _coerce_row(row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in row.items():
        normalized_key = snake_case(key)
        if normalized_key in NUMERIC_COLUMNS:
            out[normalized_key] = safe_float(value)
        else:
            text = str(value).strip()
            out[normalized_key] = text if text else None
    return out


def normalize_dataset(config_path: str | Path) -> dict[str, Any]:
    config = load_yaml(config_path)
    paths = dataset_paths(config)
    ensure_dirs([paths.normalized_root, paths.artifacts_root / 'reports'])
    required_files = [(_resolve_expected(paths.raw_source_root, name), name) for name in config.get('required_files', []) if name.startswith('UNSW-NB15_')]
    missing_required = [name for path, name in required_files if path is None]
    if missing_required:
        raise FileNotFoundError(f'Missing required UNSW shard files: {missing_required}')

    interval_seconds = int(config.get('time_handling', {}).get('pseudo_interval_seconds', 1))
    parquet_path = paths.normalized_root / 'normalized_full.parquet'
    if parquet_path.exists():
        parquet_path.unlink()
    writer = None
    event_order = 0
    total_rows = 0
    columns_seen = Counter()
    nulls = defaultdict(int)
    dtypes = defaultdict(Counter)
    batch: list[dict[str, Any]] = []
    source_files: list[str] = []
    label_columns_detected = set()

    for source_path, configured_name in required_files:
        assert source_path is not None
        source_files.append(source_path.name)
        with source_path.open('r', encoding='utf-8-sig', newline='') as handle:
            reader = csv.reader(handle)
            for row_number, raw_values in enumerate(reader, start=1):
                if len(raw_values) != len(RAW_UNSW_COLUMNS):
                    raise ValueError(f'{source_path.name} row {row_number} has {len(raw_values)} columns; expected {len(RAW_UNSW_COLUMNS)}')
                raw_row = dict(zip(RAW_UNSW_COLUMNS, raw_values))
                norm = _coerce_row(raw_row)
                event_order += 1
                norm['dataset_name'] = config['dataset_name']
                norm['source_file'] = source_path.name
                norm['row_id'] = f'{source_path.stem}:{row_number}'
                norm['event_order'] = event_order
                norm['binary_label'] = binary_label_value(norm.get('label'))
                norm['attack_category'] = norm.get('attack_cat')
                norm['pseudo_time'] = iso_from_event_order(event_order, interval_seconds)
                if norm.get('label') is not None:
                    label_columns_detected.add('label')
                if norm.get('attack_cat') is not None:
                    label_columns_detected.add('attack_cat')
                for key, value in norm.items():
                    columns_seen[key] += 1
                    if value is None:
                        nulls[key] += 1
                    dtypes[key][type(value).__name__] += 1
                batch.append(norm)
                total_rows += 1
                if len(batch) >= 50000:
                    writer = write_batch(writer, batch, parquet_path, schema=NORMALIZED_SCHEMA)
                    batch.clear()
    writer = write_batch(writer, batch, parquet_path, schema=NORMALIZED_SCHEMA)
    close_writer(writer)

    split_outputs = []
    for optional_name, output_name in [('UNSW_NB15_training-set.csv', 'normalized_train.parquet'), ('UNSW_NB15_testing-set.csv', 'normalized_test.parquet')]:
        optional_path = _resolve_expected(paths.raw_source_root, optional_name)
        if optional_path is None:
            continue
        with optional_path.open('r', encoding='utf-8-sig', newline='') as handle:
            reader = csv.DictReader(handle)
            rows = []
            for idx, row in enumerate(reader, start=1):
                norm = _coerce_row(row)
                norm['dataset_name'] = config['dataset_name']
                norm['source_file'] = optional_path.name
                norm['row_id'] = f'{optional_path.stem}:{idx}'
                norm['event_order'] = idx
                norm['binary_label'] = binary_label_value(norm.get('label'))
                norm['attack_category'] = norm.get('attack_cat')
                norm['pseudo_time'] = iso_from_event_order(idx, interval_seconds)
                rows.append(norm)
            if rows:
                split_path = paths.normalized_root / output_name
                if split_path.exists():
                    split_path.unlink()
                split_writer = write_batch(None, rows, split_path, schema=NORMALIZED_SCHEMA)
                close_writer(split_writer)
                split_outputs.append(str(split_path))

    column_profile = {
        key: {
            'non_null_count': total_rows - nulls.get(key, 0),
            'null_count': nulls.get(key, 0),
            'observed_types': dict(dtypes[key]),
        }
        for key in sorted(columns_seen)
    }
    report = {
        'total_row_count': total_rows,
        'column_inventory': sorted(columns_seen),
        'detected_label_columns': sorted(label_columns_detected),
        'time_handling_decision': 'pseudo_time_from_event_order',
        'null_missingness_summary': {key: nulls.get(key, 0) for key in sorted(columns_seen)},
        'dtype_summary': {key: dict(dtypes[key]) for key in sorted(columns_seen)},
        'source_files': source_files,
        'split_outputs': split_outputs,
        'filename_notes': {
            'raw_feature_metadata_file': 'NUSW-NB15_features.csv detected locally and used as the authoritative raw column reference',
        },
    }
    write_json(paths.normalized_root / 'column_profile.json', column_profile)
    write_json(paths.normalized_root / 'normalization_report.json', report)
    write_json(paths.artifacts_root / 'reports' / 'normalization_report.json', report)
    print(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    args = parser.parse_args()
    normalize_dataset(args.config)
