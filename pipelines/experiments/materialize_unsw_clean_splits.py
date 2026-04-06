from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from pipelines.common import repo_path, write_json
from pipelines.experiments.run_unsw_baselines import _load_records
from pipelines.experiments.split_utils import choose_viable_split, load_split_config

SCALES = [30, 60, 300, 900]


def run(config_path: str | Path = repo_path('configs', 'models', 'unsw_eval_split.yaml')) -> dict:
    config = load_split_config(config_path)
    out_dir = repo_path('data', 'artifacts', 'unsw_nb15', 'reports', 'unsw_split_manifests')
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = {'config': config, 'scales': []}
    for scale in SCALES:
        records = _load_records(scale)
        train, test, manifest = choose_viable_split(records, config, scale)
        payload = asdict(manifest)
        payload['train_count'] = len(train)
        payload['test_count'] = len(test)
        write_json(out_dir / f'unsw_split_manifest_{scale}s.json', payload)
        summary['scales'].append(payload)
    write_json(repo_path('data', 'artifacts', 'unsw_nb15', 'reports', 'unsw_clean_split_summary.json'), summary)
    print(json.dumps({'manifest_dir': str(out_dir), 'all_viable': all(item['viable'] for item in summary['scales'])}, indent=2))
    return summary


if __name__ == '__main__':
    run()
