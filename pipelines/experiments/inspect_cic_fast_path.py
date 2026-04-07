from __future__ import annotations

"""Inspect CIC artifacts and recommend the cheapest deviation patch path."""

import json
from pathlib import Path

import pyarrow.dataset as ds

from pipelines.common import repo_path, write_json


def build_report() -> dict:
    artifacts = {
        'normalized_full': repo_path('data', 'staging', 'cic_ids2017', 'normalized', 'normalized_full.parquet'),
        'windows': repo_path('data', 'derived', 'cic_ids2017', 'windows', 'windows.parquet'),
        'macrostates': repo_path('data', 'derived', 'cic_ids2017', 'macrostates', 'macrostates.parquet'),
        'transition_pairs': repo_path('data', 'derived', 'cic_ids2017', 'transition_pairs', 'transition_pairs.parquet'),
    }
    payload = {'artifacts': {}, 'minimal_patch_strategy': {}}
    for name, path in artifacts.items():
        item = {'path': str(path), 'exists': path.exists(), 'size_bytes': path.stat().st_size if path.exists() else 0}
        if path.exists():
            dataset = ds.dataset(path, format='parquet')
            item['schema_names'] = dataset.schema.names
            if 'scale_seconds' in dataset.schema.names:
                item['rows_60s'] = dataset.count_rows(filter=ds.field('scale_seconds') == 60)
        payload['artifacts'][name] = item

    payload['minimal_patch_strategy'] = {
        'cheap_patch_path_exists': True,
        'patch_mode': 'write_new_60s_augmented_macrostate_file',
        'reusable_files': [
            str(artifacts['windows']),
            str(artifacts['macrostates']),
        ],
        'columns_needed': ['window_id', 'scale_seconds', 'binary_label', 'service_distribution_json'],
        'estimated_runtime_risk': 'low_to_moderate',
        'recommendation': 'Use a 60s-only train-benign service-distribution baseline and write a patched macrostate artifact for runtime joins.',
    }
    return payload


def write_markdown(report: dict, path: Path) -> None:
    lines = [
        '# CIC Fast Patch Plan',
        '',
        '## Reusable Artifacts',
        '',
    ]
    for name, item in report['artifacts'].items():
        lines.extend(
            [
                f"- `{name}`",
                f"  - path: `{item['path']}`",
                f"  - exists: `{item['exists']}`",
                f"  - size_bytes: `{item['size_bytes']}`",
                f"  - rows_60s: `{item.get('rows_60s')}`",
            ]
        )
    lines.extend(
        [
            '',
            '## Minimal Patch Strategy',
            '',
            f"- patch_mode: `{report['minimal_patch_strategy']['patch_mode']}`",
            f"- columns_needed: `{report['minimal_patch_strategy']['columns_needed']}`",
            f"- estimated_runtime_risk: `{report['minimal_patch_strategy']['estimated_runtime_risk']}`",
            f"- recommendation: {report['minimal_patch_strategy']['recommendation']}",
        ]
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main() -> None:
    report = build_report()
    reports_dir = repo_path('data', 'artifacts', 'cic_ids2017', 'reports')
    json_path = reports_dir / 'cic_fast_patch_plan.json'
    md_path = reports_dir / 'cic_fast_patch_plan.md'
    write_json(json_path, report)
    write_markdown(report, md_path)
    print(json.dumps({'json': str(json_path), 'md': str(md_path)}, indent=2))


if __name__ == '__main__':
    main()
