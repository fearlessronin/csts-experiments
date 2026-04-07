from __future__ import annotations

"""Normalize extracted CIC-IDS2017 CSVs into a staged parquet dataset."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

from pipelines.common import binary_label_value, dataset_paths, ensure_dirs, iso_from_event_order, load_yaml, snake_case, write_json

STRING_COLUMNS = {'flow_id', 'source_ip', 'destination_ip', 'timestamp', 'label'}
INT_COLUMNS = {'event_order', 'binary_label'}


def _unique_columns(columns: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    result = []
    for column in columns:
        base = snake_case(column)
        seen[base] = seen.get(base, 0) + 1
        result.append(base if seen[base] == 1 else f'{base}_{seen[base]}')
    return result


def _header_for(path: Path) -> list[str]:
    with path.open('r', encoding='utf-8-sig', newline='') as handle:
        return next(csv.reader(handle))


def _binary_labels(label_array: pa.Array) -> pa.Array:
    values = []
    for value in label_array:
        raw = value.as_py()
        text = '' if raw is None else str(raw).strip()
        lowered = text.lower()
        if lowered in {'', 'none'}:
            values.append(None)
        elif lowered == 'benign':
            values.append(0)
        else:
            fallback = binary_label_value(text)
            values.append(1 if fallback is None else fallback)
    return pa.array(values, type=pa.int64())


def _attack_categories(label_array: pa.Array) -> pa.Array:
    values = []
    for value in label_array:
        raw = value.as_py()
        text = '' if raw is None else str(raw).strip()
        values.append(None if text.lower() in {'', 'benign'} else text)
    return pa.array(values, type=pa.string())


def _event_times(timestamp_array: pa.Array, start_event_order: int, interval_seconds: int) -> tuple[pa.Array, pa.Array, int, int]:
    event_times = []
    time_sources = []
    native_count = 0
    pseudo_count = 0
    for idx, value in enumerate(timestamp_array):
        raw = value.as_py()
        text = '' if raw is None else str(raw).strip()
        if text:
            event_times.append(text)
            time_sources.append('native_timestamp')
            native_count += 1
        else:
            event_times.append(iso_from_event_order(start_event_order + idx + 1, interval_seconds))
            time_sources.append('pseudo_time_from_event_order')
            pseudo_count += 1
    return pa.array(event_times, type=pa.string()), pa.array(time_sources, type=pa.string()), native_count, pseudo_count


def _read_csv_fast(path: Path, normalized_columns: list[str]) -> pa.Table:
    column_types = {column: pa.string() for column in normalized_columns if column in STRING_COLUMNS}
    return pacsv.read_csv(
        path,
        read_options=pacsv.ReadOptions(skip_rows=1, column_names=normalized_columns, encoding='latin1'),
        convert_options=pacsv.ConvertOptions(
            column_types=column_types,
            null_values=['', 'Infinity', '-Infinity', 'inf', '-inf', 'NaN', 'nan'],
            strings_can_be_null=True,
        ),
    )


def _standardize_table(table: pa.Table) -> pa.Table:
    names = []
    arrays = []
    for column_name in table.column_names:
        column = table[column_name]
        if column_name in STRING_COLUMNS or column_name in {'dataset_name', 'source_file', 'row_id', 'attack_category', 'event_time', 'time_source'}:
            array = pc.cast(column, pa.string())
        elif column_name in INT_COLUMNS:
            array = pc.cast(column, pa.int64())
        else:
            array = pc.cast(column, pa.float64())
        names.append(column_name)
        arrays.append(array)
    return pa.table(arrays, names=names)


def normalize_dataset(config_path: str | Path) -> dict[str, Any]:
    config = load_yaml(config_path)
    paths = dataset_paths(config)
    extraction_root = paths.extraction_root
    if extraction_root is None:
        raise ValueError('CIC normalization requires extraction_root in dataset config')
    ensure_dirs([paths.normalized_root, paths.artifacts_root / 'reports'])

    extraction_report = json.loads((paths.artifacts_root / 'validation' / 'extraction_report.json').read_text(encoding='utf-8'))
    csv_files = [Path(path) for path in extraction_report.get('candidate_labelled_flow_files', [])]
    if not csv_files:
        csv_files = [Path(path) for path in extraction_report.get('candidate_ml_csv_files', [])]
    if not csv_files:
        raise FileNotFoundError('No extracted CIC CSV files available for normalization')

    parquet_path = paths.normalized_root / 'normalized_full.parquet'
    if parquet_path.exists():
        parquet_path.unlink()

    first_header = _header_for(csv_files[0])
    normalized_columns = _unique_columns(first_header)
    writer: pq.ParquetWriter | None = None
    event_order = 0
    total_rows = 0
    source_files: list[str] = []
    label_counts = Counter()
    nulls = defaultdict(int)
    dtypes = defaultdict(Counter)
    timestamp_native_count = 0
    timestamp_pseudo_count = 0
    normalization_warnings: list[str] = []

    interval_seconds = int(config.get('time_handling', {}).get('pseudo_interval_seconds', 1))

    try:
        for csv_path in csv_files:
            source_files.append(csv_path.name)
            raw_header = _header_for(csv_path)
            if raw_header != first_header:
                normalization_warnings.append(f'Header mismatch detected in {csv_path.name}; aligned by first-header schema order')
            table = _read_csv_fast(csv_path, normalized_columns)
            row_count = table.num_rows
            event_orders = pa.array(range(event_order + 1, event_order + row_count + 1), type=pa.int64())
            row_ids = pa.array([f'{csv_path.stem}:{index}' for index in range(1, row_count + 1)], type=pa.string())
            dataset_names = pa.array([config['dataset_name']] * row_count, type=pa.string())
            source_names = pa.array([csv_path.name] * row_count, type=pa.string())
            label_array = table['label'] if 'label' in table.column_names else pa.array([None] * row_count, type=pa.string())
            binary_labels = _binary_labels(label_array)
            attack_categories = _attack_categories(label_array)
            timestamp_array = table['timestamp'] if 'timestamp' in table.column_names else pa.array([None] * row_count, type=pa.string())
            event_times, time_sources, native_count, pseudo_count = _event_times(timestamp_array, event_order, interval_seconds)
            timestamp_native_count += native_count
            timestamp_pseudo_count += pseudo_count

            table = table.append_column('dataset_name', dataset_names)
            table = table.append_column('source_file', source_names)
            table = table.append_column('row_id', row_ids)
            table = table.append_column('event_order', event_orders)
            table = table.append_column('binary_label', binary_labels)
            table = table.append_column('attack_category', attack_categories)
            table = table.append_column('event_time', event_times)
            table = table.append_column('time_source', time_sources)
            table = _standardize_table(table)

            for value in pc.value_counts(label_array).to_pylist():
                label = value['values']
                count = value['counts']
                if label is not None:
                    label_counts[str(label)] += int(count)

            for column_name in table.column_names:
                column = table[column_name]
                nulls[column_name] += int(column.null_count)
                dtype_name = str(column.type)
                dtypes[column_name][dtype_name] += row_count

            if writer is None:
                writer = pq.ParquetWriter(parquet_path, table.schema)
            writer.write_table(table)
            event_order += row_count
            total_rows += row_count
            print(json.dumps({'status': 'running', 'file': csv_path.name, 'rows_in_file': row_count, 'rows_total': total_rows}, indent=2))
    finally:
        if writer is not None:
            writer.close()

    columns = table.column_names if total_rows else []
    column_profile = {
        key: {
            'non_null_count': total_rows - nulls.get(key, 0),
            'null_count': nulls.get(key, 0),
            'observed_types': dict(dtypes[key]),
        }
        for key in sorted(columns)
    }
    timestamp_decision = 'native_timestamp_preserved' if timestamp_native_count else 'pseudo_time_from_event_order'
    report = {
        'total_row_count': total_rows,
        'detected_csv_files_used': source_files,
        'selected_input_family': 'generated_labelled_flows' if 'TrafficLabelling' in str(csv_files[0]) else 'machine_learning_csv',
        'label_distribution': dict(label_counts),
        'timestamp_handling_decision': timestamp_decision,
        'native_timestamp_row_count': timestamp_native_count,
        'pseudo_timestamp_row_count': timestamp_pseudo_count,
        'null_missingness_summary': {key: nulls.get(key, 0) for key in sorted(columns)},
        'dtype_summary': {key: dict(dtypes[key]) for key in sorted(columns)},
        'normalization_warnings': normalization_warnings,
        'column_inventory': sorted(columns),
        'notes': [
            'GeneratedLabelledFlows was preferred for normalization because it preserves endpoint identity and timestamps needed for thin CSTS mapping.',
            'MachineLearningCSV remains available in extracted staging but was not the primary normalized source for this first pass.',
        ],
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
