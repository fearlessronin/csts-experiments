from __future__ import annotations

import argparse
import json
from pathlib import Path

from pipelines.common import dataset_paths, ensure_dirs, load_yaml, sha256_file, write_json


def _resolve_expected(root: Path, expected_name: str) -> tuple[Path | None, str | None]:
    exact = root / expected_name
    if exact.exists():
        return exact, None
    lowered = expected_name.lower().replace('unsw', 'nusw', 1)
    for candidate in root.rglob('*'):
        if not candidate.is_file():
            continue
        name = candidate.name.lower()
        if name == expected_name.lower() or name == lowered:
            return candidate, candidate.name
    return None, None


def validate_dataset(config_path: str | Path) -> dict:
    config = load_yaml(config_path)
    paths = dataset_paths(config)
    ensure_dirs([
        paths.repo_raw_root / 'manifests',
        paths.repo_raw_root / 'checksums',
        paths.artifacts_root / 'validation',
    ])
    detected_files = {}
    filename_aliases = {}
    missing_required = []
    optional_detected = []
    file_sizes = {}
    checksums = {}
    all_detected_paths = []

    for name in config.get('required_files', []):
        resolved, alias = _resolve_expected(paths.raw_source_root, name)
        if resolved is None:
            missing_required.append(name)
            continue
        detected_files[name] = str(resolved)
        if alias and alias != name:
            filename_aliases[name] = alias
        all_detected_paths.append(resolved)

    for name in config.get('optional_files', []):
        resolved, alias = _resolve_expected(paths.raw_source_root, name)
        if resolved is None:
            continue
        optional_detected.append(name)
        detected_files[name] = str(resolved)
        if alias and alias != name:
            filename_aliases[name] = alias
        all_detected_paths.append(resolved)

    for path in sorted(set(all_detected_paths)):
        rel = str(path.relative_to(paths.raw_source_root)) if path.is_relative_to(paths.raw_source_root) else path.name
        file_sizes[rel] = path.stat().st_size
        checksums[rel] = sha256_file(path)

    manifest = {
        'dataset_name': config['dataset_name'],
        'raw_source_root': str(paths.raw_source_root),
        'detected_files': detected_files,
        'filename_aliases': filename_aliases,
        'missing_required_files': missing_required,
        'detected_optional_files': optional_detected,
    }
    report = {
        'raw_source_path': str(paths.raw_source_root),
        'detected_filenames': sorted(Path(value).name for value in detected_files.values()),
        'missing_required_files': missing_required,
        'detected_optional_files': optional_detected,
        'file_sizes': file_sizes,
        'checksum_map': checksums,
        'filename_aliases': filename_aliases,
        'ready': not missing_required,
    }
    write_json(paths.repo_raw_root / 'manifests' / 'manifest.json', manifest)
    write_json(paths.repo_raw_root / 'checksums' / 'checksums.json', checksums)
    write_json(paths.artifacts_root / 'validation' / 'validation_report.json', report)
    print(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    args = parser.parse_args()
    validate_dataset(args.config)
