from __future__ import annotations

"""Inspect local CIC-IDS2017 zip files without extracting them."""

import argparse
from pathlib import Path

from pipelines.common import repo_path, write_json


def infer_dataset_type(path: Path) -> tuple[str, bool, str]:
    name = path.name.lower()
    if 'machinelearningcsv' in name:
        return 'cic_ids2017_machine_learning_csv', True, 'Preferred first-pass CIC-IDS2017 source'
    if 'generatedlabelledflows' in name or 'generatedlabeledflows' in name:
        return 'cic_ids2017_generated_labelled_flows', True, 'Secondary CIC-IDS2017 flow source'
    if 'kddcup' in name:
        return 'kddcup', False, 'Present locally but not selected for this milestone'
    return 'unknown', False, 'Not selected for CIC-IDS2017 ingestion'


def build_inventory(source_root: Path) -> dict:
    entries = []
    zip_files = sorted(source_root.rglob('*.zip'))
    for path in zip_files:
        dataset_type, selected, notes = infer_dataset_type(path)
        entries.append(
            {
                'file_name': path.name,
                'full_local_path': str(path),
                'size_bytes': path.stat().st_size,
                'inferred_dataset_type': dataset_type,
                'selected_for_ingestion': selected,
                'notes': notes,
            }
        )

    inventory = {
        'source_root': str(source_root),
        'zip_file_count': len(entries),
        'machine_learning_csv_present': any(e['inferred_dataset_type'] == 'cic_ids2017_machine_learning_csv' for e in entries),
        'generated_labelled_flows_present': any(e['inferred_dataset_type'] == 'cic_ids2017_generated_labelled_flows' for e in entries),
        'kddcup_present': any(e['inferred_dataset_type'] == 'kddcup' for e in entries),
        'entries': entries,
    }
    return inventory


def write_markdown(report: dict, path: Path) -> None:
    lines = [
        '# Local CIC-IDS2017 Zip Inventory',
        '',
        f"- Source root: `{report['source_root']}`",
        f"- MachineLearningCSV present: `{report['machine_learning_csv_present']}`",
        f"- GeneratedLabelledFlows present: `{report['generated_labelled_flows_present']}`",
        f"- KDDCup present: `{report['kddcup_present']}`",
        '',
        '## Files',
        '',
    ]
    for entry in report['entries']:
        lines.extend(
            [
                f"- `{entry['file_name']}`",
                f"  - type: `{entry['inferred_dataset_type']}`",
                f"  - selected: `{entry['selected_for_ingestion']}`",
                f"  - size_bytes: `{entry['size_bytes']}`",
                f"  - path: `{entry['full_local_path']}`",
                f"  - notes: {entry['notes']}",
            ]
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--source-root', default=r'C:\Users\fearl\Downloads\csts')
    args = parser.parse_args()

    source_root = Path(args.source_root)
    report = build_inventory(source_root)
    reports_root = repo_path('data', 'artifacts', 'cic_ids2017', 'reports')
    json_path = reports_root / 'local_zip_inventory.json'
    md_path = reports_root / 'local_zip_inventory.md'
    write_json(json_path, report)
    write_markdown(report, md_path)
    print(json_path)
    print(md_path)


if __name__ == '__main__':
    main()
