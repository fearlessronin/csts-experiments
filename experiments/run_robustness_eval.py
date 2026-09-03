from __future__ import annotations

import argparse
import csv
import json
import shutil
import os
import tempfile
from pathlib import Path
import subprocess
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RESULTS_TABLES = ROOT / 'results' / 'tables'
RESULTS_METRICS = ROOT / 'results' / 'metrics'
ENVB_RAW = ROOT / 'data' / 'raw' / 'envB'
PERT_ROOT = ROOT / 'data' / 'perturb' / 'envB'
LEVELS = ['P0', 'P1', 'P2', 'P3']
FILES = ['auth_envB.csv', 'flow_envB.csv', 'procfile_envB.csv']


def _run(cmd: list[str], *, allow_fail: bool = False, cwd: Path = ROOT, env: dict[str, str] | None = None) -> bool:
    print('+', ' '.join(cmd))
    res = subprocess.run(cmd, cwd=cwd, env=env)
    if res.returncode != 0 and not allow_fail:
        raise subprocess.CalledProcessError(res.returncode, cmd)
    return res.returncode == 0


def _load_metrics(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding='utf-8'))
    return (data.get('result') or {}).get('metrics') or data.get('metrics') or {}


def _isolated_workspace(level: str, parent: Path) -> tuple[Path, dict[str, str]]:
    """Create a disposable child workspace containing a perturbed EnvB copy."""
    work = parent / level
    shutil.copytree(ROOT / 'src', work / 'src')
    shutil.copytree(ROOT / 'experiments', work / 'experiments', ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copytree(ROOT / 'data' / 'raw' / 'envA', work / 'data' / 'raw' / 'envA')
    shutil.copytree(PERT_ROOT / level, work / 'data' / 'raw' / 'envB', ignore=shutil.ignore_patterns('schema_maps.json'))
    (work / 'results' / 'metrics').mkdir(parents=True)
    (work / 'data' / 'csts').mkdir(parents=True)
    for path in (ROOT / 'data' / 'csts').glob('envA_*.parquet'):
        shutil.copy2(path, work / 'data' / 'csts' / path.name)
    child_env = os.environ.copy()
    child_env['PYTHONPATH'] = str(work / 'src')
    return work, child_env


def _slope(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    return (values[-1] - values[0]) / float(len(values) - 1)


def main() -> int:
    parser = argparse.ArgumentParser(description='Run schema perturbation robustness eval for baseline and CSTS LM transfer')
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--window-minutes', type=int, default=30)
    args = parser.parse_args()

    py = sys.executable
    _run([py, '-m', 'experiments.run_schema_perturb', '--seed', str(args.seed)])

    rows: list[dict[str, Any]] = []
    statuses: list[dict[str, str]] = []
    with tempfile.TemporaryDirectory(prefix='csts-robustness-') as temp:
        temp_root = Path(temp)
        for level in LEVELS:
            print(f'\\n=== Robustness level {level} ===')
            work, child_env = _isolated_workspace(level, temp_root)
            substrate_ok = _run([py, '-m', 'experiments.run_build_substrate', '--env', 'envB'], allow_fail=True, cwd=work, env=child_env)

            if not substrate_ok:
                print(f'substrate build failed at {level}; recording zeros for baseline and csts')
                rows.append({
                    'task': 'lm', 'perturb_level': level, 'method': 'baseline',
                    'f1_at_0p5': 0.0, 'auroc': 0.0, 'best_f1': 0.0, 'best_f1_threshold': 0.5,
                })
                rows.append({
                    'task': 'lm', 'perturb_level': level, 'method': 'csts',
                    'f1_at_0p5': 0.0, 'auroc': 0.0, 'best_f1': 0.0, 'best_f1_threshold': 0.5,
                })
                statuses.append({'perturb_level': level, 'stage': 'substrate', 'status': 'unexpected_failure' if level == 'P0' else 'expected_failure'})
                continue

            statuses.append({'perturb_level': level, 'stage': 'substrate', 'status': 'success'})

            baseline_ok = _run([py, '-m', 'experiments.run_train_eval_lm', '--baseline', '--train', 'envA', '--test', 'envB', '--window-minutes', str(args.window_minutes), '--seed', str(args.seed)], allow_fail=True, cwd=work, env=child_env)
            if baseline_ok:
                b = _load_metrics(work / 'results' / 'metrics' / 'lm_baseline_envA_to_envB.json')
                b_row = {
                    'task': 'lm',
                    'perturb_level': level,
                    'method': 'baseline',
                    'f1_at_0p5': b.get('f1_at_0p5', b.get('f1', 0.0)),
                    'auroc': b.get('auroc', 0.0),
                    'best_f1': b.get('best_f1', b.get('f1', 0.0)),
                    'best_f1_threshold': b.get('best_f1_threshold', 0.5),
                }
            else:
                print(f'baseline eval failed at {level}; recording zeros')
                b_row = {
                    'task': 'lm', 'perturb_level': level, 'method': 'baseline',
                    'f1_at_0p5': 0.0, 'auroc': 0.0, 'best_f1': 0.0, 'best_f1_threshold': 0.5,
                }
            rows.append(b_row)
            statuses.append({'perturb_level': level, 'stage': 'baseline', 'status': 'success' if baseline_ok else ('unexpected_failure' if level == 'P0' else 'expected_failure')})

            csts_ok = _run([py, '-m', 'experiments.run_train_eval_lm', '--csts', '--train', 'envA', '--test', 'envB', '--window-minutes', str(args.window_minutes), '--seed', str(args.seed)], allow_fail=True, cwd=work, env=child_env)
            if csts_ok:
                c = _load_metrics(work / 'results' / 'metrics' / 'lm_csts_envA_to_envB.json')
                c_row = {
                    'task': 'lm',
                    'perturb_level': level,
                    'method': 'csts',
                    'f1_at_0p5': c.get('f1_at_0p5', c.get('f1', 0.0)),
                    'auroc': c.get('auroc', 0.0),
                    'best_f1': c.get('best_f1', c.get('f1', 0.0)),
                    'best_f1_threshold': c.get('best_f1_threshold', 0.5),
                }
            else:
                print(f'csts eval failed at {level}; recording zeros')
                c_row = {
                    'task': 'lm', 'perturb_level': level, 'method': 'csts',
                    'f1_at_0p5': 0.0, 'auroc': 0.0, 'best_f1': 0.0, 'best_f1_threshold': 0.5,
                }
            rows.append(c_row)
            statuses.append({'perturb_level': level, 'stage': 'csts', 'status': 'success' if csts_ok else ('unexpected_failure' if level == 'P0' else 'expected_failure')})

    RESULTS_TABLES.mkdir(parents=True, exist_ok=True)
    out_csv = RESULTS_TABLES / 'table_robustness.csv'
    fieldnames = ['task', 'perturb_level', 'method', 'f1_at_0p5', 'auroc', 'best_f1', 'best_f1_threshold']
    with out_csv.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow(r)
    (RESULTS_METRICS / 'robustness_status.json').write_text(json.dumps(statuses, indent=2) + '\n', encoding='utf-8')

    base_rows = [r for r in rows if r['method'] == 'baseline']
    csts_rows = [r for r in rows if r['method'] == 'csts']
    base_rows.sort(key=lambda r: r['perturb_level'])
    csts_rows.sort(key=lambda r: r['perturb_level'])

    base_f1 = [float(r['f1_at_0p5']) for r in base_rows]
    csts_f1 = [float(r['f1_at_0p5']) for r in csts_rows]
    base_auc = [float(r['auroc']) for r in base_rows]
    csts_auc = [float(r['auroc']) for r in csts_rows]
    base_best = [float(r['best_f1']) for r in base_rows]
    csts_best = [float(r['best_f1']) for r in csts_rows]

    summary = {
        'degradation_slopes_per_level_step': {
            'baseline': {
                'f1_at_0p5_slope': _slope(base_f1),
                'auroc_slope': _slope(base_auc),
                'best_f1_slope': _slope(base_best),
            },
            'csts': {
                'f1_at_0p5_slope': _slope(csts_f1),
                'auroc_slope': _slope(csts_auc),
                'best_f1_slope': _slope(csts_best),
            },
        },
        'P0_to_P3_delta': {
            'baseline': {
                'f1_at_0p5': base_f1[-1] - base_f1[0],
                'auroc': base_auc[-1] - base_auc[0],
                'best_f1': base_best[-1] - base_best[0],
            },
            'csts': {
                'f1_at_0p5': csts_f1[-1] - csts_f1[0],
                'auroc': csts_auc[-1] - csts_auc[0],
                'best_f1': csts_best[-1] - csts_best[0],
            },
        },
    }

    print('\\nRobustness degradation summary (baseline vs CSTS)')
    print(json.dumps(summary, indent=2))
    print(f'\\nwrote {out_csv}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
