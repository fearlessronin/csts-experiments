from __future__ import annotations

"""Validate and extract local CIC-IDS2017 zip files."""

import argparse
import json
import zipfile
from pathlib import Path

from pipelines.common import dataset_paths, ensure_dirs, load_yaml, repo_path, sha256_file, write_json


def _classify_zip(path: Path) -> str:
    name = path.name.lower()
    if 'machinelearningcsv' in name:
        return 'machine_learning_csv'
    if 'generatedlabelledflows' in name or 'generatedlabeledflows' in name:
        return 'generated_labelled_flows'
    if 'kddcup' in name:
        return 'kddcup'
    return 'unknown'


def _select_zips(source_root: Path, config: dict) -> tuple[list[Path], list[dict]]:
    candidates = []
    inventory = []
    for path in sorted(source_root.rglob('*.zip')):
        dataset_type = _classify_zip(path)
        selected = dataset_type == 'machine_learning_csv' or (
            dataset_type == 'generated_labelled_flows' and bool(config.get('accept_generated_labelled_flows'))
        )
        inventory.append(
            {
                'file_name': path.name,
                'full_local_path': str(path),
                'dataset_type': dataset_type,
                'selected_for_extraction': selected,
            }
        )
        if selected:
            candidates.append(path)
    return candidates, inventory


def _inspect_zip(path: Path) -> dict:
    with zipfile.ZipFile(path) as handle:
        members = handle.infolist()
        csv_members = [info.filename for info in members if info.filename.lower().endswith('.csv')]
        return {
            'zip_file': str(path),
            'member_count': len(members),
            'csv_members': csv_members,
            'top_level_entries': sorted({info.filename.split('/')[0].strip() for info in members if info.filename.strip()}),
        }


def _extract_zip(path: Path, extraction_root: Path) -> list[str]:
    extracted = []
    with zipfile.ZipFile(path) as handle:
        for info in handle.infolist():
            if info.is_dir():
                continue
            if not info.filename.lower().endswith('.csv'):
                continue
            clean_parts = [part.strip() for part in info.filename.replace('\\', '/').split('/') if part.strip()]
            target = extraction_root.joinpath(*clean_parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with handle.open(info) as src, target.open('wb') as dst:
                dst.write(src.read())
            extracted.append(str(target))
    return extracted


def validate_and_extract(config_path: str | Path) -> dict:
    config = load_yaml(config_path)
    paths = dataset_paths(config)
    extraction_root = paths.extraction_root or repo_path('data', 'staging', config['dataset_name'], 'extracted')
    ensure_dirs(
        [
            paths.repo_raw_root / 'manifests',
            paths.repo_raw_root / 'checksums',
            paths.artifacts_root / 'validation',
            extraction_root,
        ]
    )

    selected_zips, inventory = _select_zips(paths.raw_source_root, config)
    zip_checksums = {path.name: sha256_file(path) for path in selected_zips}
    zip_inspection = [_inspect_zip(path) for path in selected_zips]

    extracted_paths = []
    for path in selected_zips:
        extracted_paths.extend(_extract_zip(path, extraction_root))

    extracted_csvs = sorted(str(path) for path in extraction_root.rglob('*.csv'))
    candidate_ml_csvs = [path for path in extracted_csvs if 'machinelearningcve' in path.lower()]
    candidate_labelled_csvs = [path for path in extracted_csvs if 'trafficlabelling' in path.lower() or 'trafficlabeling' in path.lower()]

    manifest = {
        'dataset_name': config['dataset_name'],
        'raw_source_root': str(paths.raw_source_root),
        'selected_zip_files': [str(path) for path in selected_zips],
        'zip_inventory': inventory,
    }
    write_json(paths.repo_raw_root / 'manifests' / 'manifest.json', manifest)
    write_json(paths.repo_raw_root / 'checksums' / 'checksums.json', zip_checksums)

    report = {
        'zip_files_used': [str(path) for path in selected_zips],
        'zip_checksums': zip_checksums,
        'zip_inspection': zip_inspection,
        'extracted_paths': extracted_paths,
        'discovered_csv_files': extracted_csvs,
        'candidate_ml_csv_files': candidate_ml_csvs,
        'candidate_labelled_flow_files': candidate_labelled_csvs,
        'duplicates_or_ambiguities': [],
        'ready': bool(candidate_ml_csvs or candidate_labelled_csvs),
        'extraction_root': str(extraction_root),
    }
    write_json(paths.artifacts_root / 'validation' / 'extraction_report.json', report)
    print(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    args = parser.parse_args()
    validate_and_extract(args.config)
