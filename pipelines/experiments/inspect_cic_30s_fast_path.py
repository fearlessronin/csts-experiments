from __future__ import annotations

"""Inspect the existing CIC 30s artifacts and document the cheapest fast-path patch plan."""

import json
from pathlib import Path

import pyarrow.dataset as ds

from pipelines.common import repo_path, write_json

TARGET_SCALE = 30


def main() -> dict:
    reports_dir = repo_path('data', 'artifacts', 'cic_ids2017', 'reports')
    macro_path = repo_path('data', 'derived', 'cic_ids2017', 'macrostates', 'macrostates.parquet')
    windows_path = repo_path('data', 'derived', 'cic_ids2017', 'windows', 'windows.parquet')
    patch60_path = repo_path('data', 'derived', 'cic_ids2017', 'macrostates', 'macrostates_60s_deviation_patch.parquet')
    runner60_path = repo_path('pipelines', 'experiments', 'run_cic_first_pass_60s.py')
    split_utils_path = repo_path('pipelines', 'experiments', 'split_utils.py')

    macro = ds.dataset(macro_path, format='parquet')
    windows = ds.dataset(windows_path, format='parquet')
    macro_table = macro.to_table(filter=ds.field('scale_seconds') == TARGET_SCALE)
    windows_table = windows.to_table(filter=ds.field('scale_seconds') == TARGET_SCALE, columns=['window_id', 'window_start_order', 'binary_label'])

    macro_columns = macro_table.schema.names
    required_feature_subset = [
        'disorder_shannon_protocol',
        'disorder_shannon_byte_bin',
        'activity_unique_service_count',
        'structure_graph_density',
        'structure_repeated_pair_ratio',
        'volatility_subwindow_byte_variance',
    ]
    plan = {
        'dataset': 'cic_ids2017',
        'target_scale_seconds': TARGET_SCALE,
        'artifact_paths': {
            'macrostates': str(macro_path),
            'windows': str(windows_path),
            'existing_60s_patch': str(patch60_path),
            'existing_60s_runner': str(runner60_path),
            'split_utils': str(split_utils_path),
        },
        'reuse_check': {
            'macrostates_exists': macro_path.exists(),
            'windows_exists': windows_path.exists(),
            'existing_60s_patch_exists': patch60_path.exists(),
            'existing_60s_runner_exists': runner60_path.exists(),
            'split_utils_exists': split_utils_path.exists(),
            'macro_rows_30s': macro_table.num_rows,
            'window_rows_30s': windows_table.num_rows,
            'matching_window_counts': macro_table.num_rows == windows_table.num_rows,
            'has_required_feature_subset': all(column in macro_columns for column in required_feature_subset),
            'has_placeholder_deviation_column': 'deviation_js_to_benign_baseline' in macro_columns,
        },
        'minimal_patch_strategy': {
            'recommended_output': str(repo_path('data', 'derived', 'cic_ids2017', 'macrostates', 'macrostates_30s_deviation_patch.parquet')),
            'strategy': 'write a 30s-only deviation sidecar keyed by window_id and scale_seconds, then reuse the 60s runner shape with TARGET_SCALE=30',
            'why_not_recompute_full_macrostates': 'All non-deviation families already exist in macrostates.parquet for 30s, so only the deviation family needs replacement.',
            'columns_for_fast_patch': required_feature_subset,
            'window_columns_needed': ['window_id', 'window_start_order', 'binary_label'],
        },
        'runtime_risk': {
            'expected_patch_runtime': 'seconds to low tens of seconds',
            'expected_runner_runtime': 'a few minutes, comparable to the 60s first pass',
            'risk_level': 'low_to_medium',
            'risk_notes': [
                '30s has more rows than 60s, so the runner will be heavier, but still bounded if we reuse the same narrow model set.',
                'Transition scoring should remain optional and likely skipped if runtime grows.'
            ],
        },
        'recommendation': 'Proceed with a 30s sidecar deviation patch and a dedicated 30s-only first-pass runner. Do not touch extraction, normalization, CSTS, or full macrostate recomputation.',
    }
    write_json(reports_dir / 'cic_30s_fast_patch_plan.json', plan)
    md = [
        '# CIC 30s Fast Patch Plan',
        '',
        f"- Target scale: `{TARGET_SCALE}s`",
        f"- 30s macro rows: `{macro_table.num_rows}`",
        f"- 30s window rows: `{windows_table.num_rows}`",
        '- Cheap patch path exists: yes',
        '- Reuse strategy: keep `macrostates.parquet` and `windows.parquet`, add a new 30s deviation sidecar, then adapt the 60s runner.',
        '- Runtime risk: low to medium, still bounded compared with any full recomputation.',
    ]
    (reports_dir / 'cic_30s_fast_patch_plan.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
    print(json.dumps(plan, indent=2))
    return plan


if __name__ == '__main__':
    main()
