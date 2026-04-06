from __future__ import annotations

import json
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.dataset as ds

from pipelines.common import repo_path, write_json

SCALES = [30, 60, 300, 900]
ARTIFACTS = {
    'windows': repo_path('data', 'derived', 'unsw_nb15', 'windows', 'windows.parquet'),
    'macrostates': repo_path('data', 'derived', 'unsw_nb15', 'macrostates', 'macrostates.parquet'),
    'transition_pairs': repo_path('data', 'derived', 'unsw_nb15', 'transition_pairs', 'transition_pairs.parquet'),
}


def _count_scale(path: Path, scale: int) -> int:
    dataset = ds.dataset(path, format='parquet')
    return int(dataset.count_rows(filter=pc.equal(ds.field('scale_seconds'), scale)))


def build_inventory() -> dict:
    results = []
    for scale in SCALES:
        entry = {
            'scale_seconds': scale,
            'windows_path': str(ARTIFACTS['windows']),
            'macrostates_path': str(ARTIFACTS['macrostates']),
            'transition_pairs_path': str(ARTIFACTS['transition_pairs']),
        }
        entry['window_rows'] = _count_scale(ARTIFACTS['windows'], scale)
        entry['macrostate_rows'] = _count_scale(ARTIFACTS['macrostates'], scale)
        entry['transition_pair_rows'] = _count_scale(ARTIFACTS['transition_pairs'], scale)
        entry['ready'] = all(entry[key] > 0 for key in ('window_rows', 'macrostate_rows', 'transition_pair_rows'))
        results.append(entry)
    report = {'scales': results, 'all_scales_ready': all(item['ready'] for item in results)}
    return report


if __name__ == '__main__':
    reports_dir = repo_path('data', 'artifacts', 'unsw_nb15', 'reports')
    reports_dir.mkdir(parents=True, exist_ok=True)
    report = build_inventory()
    out = write_json(reports_dir / 'unsw_scale_inventory.json', report)
    print(json.dumps({'report': str(out), 'all_scales_ready': report['all_scales_ready']}, indent=2))
