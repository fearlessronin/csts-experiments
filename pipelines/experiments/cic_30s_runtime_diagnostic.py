from __future__ import annotations

import json
from pathlib import Path

from pipelines.common import repo_path, write_json


def main() -> dict:
    reports_dir = repo_path('data', 'artifacts', 'cic_ids2017', 'reports')
    patch30 = json.loads((reports_dir / 'cic_deviation_patch_30s_report.json').read_text(encoding='utf-8'))
    metrics30 = json.loads((reports_dir / 'cic_first_pass_30s_metrics.json').read_text(encoding='utf-8'))

    report = {
        'dataset': 'cic_ids2017',
        'scale_seconds': 30,
        'runtime_summary': {
            'deviation_patch_runtime_seconds': patch30['runtime_seconds'],
            'experiment_pass_runtime_seconds': metrics30['config']['runtime_seconds'],
            'dominant_step': '30s first-pass experiment runner',
        },
        'artifacts_reused': [
            str(repo_path('data', 'staging', 'cic_ids2017', 'normalized', 'normalized_full.parquet')),
            str(repo_path('data', 'derived', 'cic_ids2017', 'windows', 'windows.parquet')),
            str(repo_path('data', 'derived', 'cic_ids2017', 'macrostates', 'macrostates.parquet')),
            str(repo_path('data', 'artifacts', 'cic_ids2017', 'reports', 'cic_first_pass_60s_metrics.json')),
        ],
        'steps_to_avoid_recomputing': [
            'zip extraction',
            'normalization',
            'thin CSTS build',
            'full all-scale window generation',
            'full macrostate recomputation',
        ],
        'recommendations': [
            'Keep reusing sidecar deviation patches instead of rebuilding full macrostate artifacts.',
            'Keep pre-materialized split manifests or stable split configs for each scale.',
            'Column-prune parquet reads and stay scale-specific.',
            'Stop at 30s and 60s for now rather than jumping to an all-scale sweep.',
            'If we continue, add one next scale or cheap 60s transition scoring, not both at once.',
        ],
        'next_step_recommendation': 'Stop at 30s+60s for now and add one larger scale next only if we want broader scale sensitivity evidence.',
    }
    write_json(reports_dir / 'cic_30s_runtime_diagnostic.json', report)
    md_lines = [
        '# CIC 30s Runtime Diagnostic',
        '',
        f"- 30s deviation patch runtime: `{patch30['runtime_seconds']:.2f}s`",
        f"- 30s experiment runtime: `{metrics30['config']['runtime_seconds']:.2f}s`",
        '- Dominant step: 30s first-pass experiment runner.',
        '- Best next move: stop at 30s+60s for now, or add one larger scale only if we need another bounded scale-sensitivity checkpoint.',
    ]
    (reports_dir / 'cic_30s_runtime_diagnostic.md').write_text('\n'.join(md_lines) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    main()
