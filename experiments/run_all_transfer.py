from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
from datetime import datetime, UTC

ROOT = Path(__file__).resolve().parents[1]
RESULTS_METRICS = ROOT / 'results' / 'metrics'
RESULTS_TABLES = ROOT / 'results' / 'tables'


def _run(cmd: list[str]) -> None:
    print('+', ' '.join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)


def _git_commit() -> str | None:
    try:
        res = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=ROOT, capture_output=True, text=True, check=True)
        return res.stdout.strip() or None
    except Exception:
        return None


def _write_manifest(*, seed: int, window_minutes: int, method: str = 'all_transfer') -> None:
    RESULTS_METRICS.mkdir(parents=True, exist_ok=True)
    manifest = {
        'git_commit': _git_commit(),
        'seed': seed,
        'window_minutes': window_minutes,
        'train_env': 'envA',
        'test_env': 'envA/envB',
        'method': method,
        'timestamp': datetime.now(UTC).isoformat(),
    }
    (RESULTS_METRICS / 'run_manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')


def _load_metrics_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding='utf-8'))
    result = data.get('result') or {}
    metrics = result.get('metrics') or data.get('metrics') or {}
    return {
        'task': data.get('task', 'lm'),
        'train_env': data.get('train_env'),
        'test_env': data.get('test_env'),
        'method': data.get('method') or data.get('baseline', 'unknown'),
        'metrics': metrics,
    }


def _setting_label(train_env: str, test_env: str) -> str:
    return f'{train_env}->{test_env}'


def main() -> int:
    parser = argparse.ArgumentParser(description='Run baseline+CSTS transfer comparisons and write table_transfer.csv')
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--window-minutes', type=int, default=30)
    args = parser.parse_args()

    py = sys.executable
    runs = [
        ['--baseline', '--train', 'envA', '--test', 'envA'],
        ['--baseline', '--train', 'envA', '--test', 'envB'],
        ['--csts', '--train', 'envA', '--test', 'envA'],
        ['--csts', '--train', 'envA', '--test', 'envB'],
    ]
    for run_args in runs:
        _run([py, '-m', 'experiments.run_train_eval_lm', *run_args, '--window-minutes', str(args.window_minutes), '--seed', str(args.seed)])

    files = [
        RESULTS_METRICS / 'lm_baseline_envA_to_envA.json',
        RESULTS_METRICS / 'lm_baseline_envA_to_envB.json',
        RESULTS_METRICS / 'lm_csts_envA_to_envA.json',
        RESULTS_METRICS / 'lm_csts_envA_to_envB.json',
    ]
    rows = []
    for p in files:
        rec = _load_metrics_json(p)
        m = rec['metrics']
        rows.append(
            {
                'task': 'lm',
                'setting': _setting_label(rec['train_env'], rec['test_env']),
                'method': rec['method'],
                'f1_at_0p5': m.get('f1_at_0p5', m.get('f1', 0.0)),
                'precision_at_0p5': m.get('precision_at_0p5', m.get('precision', 0.0)),
                'recall_at_0p5': m.get('recall_at_0p5', m.get('recall', 0.0)),
                'auroc': m.get('auroc', 0.0),
                'best_f1': m.get('best_f1', m.get('f1', 0.0)),
                'best_f1_threshold': m.get('best_f1_threshold', 0.5),
            }
        )

    RESULTS_TABLES.mkdir(parents=True, exist_ok=True)
    out_csv = RESULTS_TABLES / 'table_transfer.csv'
    fieldnames = ['task', 'setting', 'method', 'f1_at_0p5', 'precision_at_0p5', 'recall_at_0p5', 'auroc', 'best_f1', 'best_f1_threshold']
    with out_csv.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow(r)

    baseline_x = next(r for r in rows if r['setting'] == 'envA->envB' and r['method'] == 'baseline')
    csts_x = next(r for r in rows if r['setting'] == 'envA->envB' and r['method'] == 'csts')
    print('\nCross-domain comparison (envA->envB)')
    print(json.dumps({
        'baseline': {'f1_at_0p5': baseline_x['f1_at_0p5'], 'best_f1': baseline_x['best_f1'], 'auroc': baseline_x['auroc']},
        'csts': {'f1_at_0p5': csts_x['f1_at_0p5'], 'best_f1': csts_x['best_f1'], 'auroc': csts_x['auroc']},
        'delta_csts_minus_baseline': {
            'f1_at_0p5': csts_x['f1_at_0p5'] - baseline_x['f1_at_0p5'],
            'best_f1': csts_x['best_f1'] - baseline_x['best_f1'],
            'auroc': csts_x['auroc'] - baseline_x['auroc'],
        },
    }, indent=2))
    print(f'\nwrote {out_csv}')

    _write_manifest(seed=args.seed, window_minutes=args.window_minutes)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
