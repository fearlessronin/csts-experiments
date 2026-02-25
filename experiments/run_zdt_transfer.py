from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RESULTS_METRICS = ROOT / 'results' / 'metrics'
RESULTS_TABLES = ROOT / 'results' / 'tables'


def _run(cmd: list[str]) -> None:
    print('+', ' '.join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)


def _metrics(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding='utf-8'))
    return (data.get('result') or {}).get('metrics') or data.get('metrics') or {}


def _row(setting: str, method: str, m: dict[str, Any]) -> dict[str, Any]:
    return {
        'task': 'zdt',
        'setting': setting,
        'method': method,
        'f1_at_0p5': m.get('f1_at_0p5', m.get('f1', 0.0)),
        'precision_at_0p5': m.get('precision_at_0p5', m.get('precision', 0.0)),
        'recall_at_0p5': m.get('recall_at_0p5', m.get('recall', 0.0)),
        'auroc': m.get('auroc', 0.0),
        'best_f1': m.get('best_f1', m.get('f1', 0.0)),
        'best_f1_threshold': m.get('best_f1_threshold', 0.5),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description='Run ZDT transfer baseline vs CSTS and write table_zdt_transfer.csv')
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--window-minutes', type=int, default=30)
    args = parser.parse_args()
    py = sys.executable

    _run([py, '-m', 'experiments.run_train_eval_zdt', '--baseline', '--train', 'envA', '--test', 'envA', '--window-minutes', str(args.window_minutes), '--seed', str(args.seed)])
    _run([py, '-m', 'experiments.run_train_eval_zdt', '--baseline', '--train', 'envA', '--test', 'envB', '--window-minutes', str(args.window_minutes), '--seed', str(args.seed)])
    _run([py, '-m', 'experiments.run_train_eval_zdt', '--csts', '--train', 'envA', '--test', 'envA', '--window-minutes', str(args.window_minutes), '--seed', str(args.seed)])
    _run([py, '-m', 'experiments.run_train_eval_zdt', '--csts', '--train', 'envA', '--test', 'envB', '--window-minutes', str(args.window_minutes), '--seed', str(args.seed)])

    rows = [
        _row('envA->envA', 'baseline', _metrics(RESULTS_METRICS / 'zdt_baseline_envA_to_envA.json')),
        _row('envA->envB', 'baseline', _metrics(RESULTS_METRICS / 'zdt_baseline_envA_to_envB.json')),
        _row('envA->envA', 'csts', _metrics(RESULTS_METRICS / 'zdt_csts_envA_to_envA.json')),
        _row('envA->envB', 'csts', _metrics(RESULTS_METRICS / 'zdt_csts_envA_to_envB.json')),
    ]

    RESULTS_TABLES.mkdir(parents=True, exist_ok=True)
    out_csv = RESULTS_TABLES / 'table_zdt_transfer.csv'
    fields = ['task', 'setting', 'method', 'f1_at_0p5', 'precision_at_0p5', 'recall_at_0p5', 'auroc', 'best_f1', 'best_f1_threshold']
    with out_csv.open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow(r)

    b = next(r for r in rows if r['setting'] == 'envA->envB' and r['method'] == 'baseline')
    c = next(r for r in rows if r['setting'] == 'envA->envB' and r['method'] == 'csts')
    print('\nZDT cross-domain comparison (baseline vs CSTS)')
    print(json.dumps({
        'baseline': {'f1_at_0p5': b['f1_at_0p5'], 'auroc': b['auroc'], 'best_f1': b['best_f1']},
        'csts': {'f1_at_0p5': c['f1_at_0p5'], 'auroc': c['auroc'], 'best_f1': c['best_f1']},
        'delta_csts_minus_baseline': {
            'f1_at_0p5': c['f1_at_0p5'] - b['f1_at_0p5'],
            'auroc': c['auroc'] - b['auroc'],
            'best_f1': c['best_f1'] - b['best_f1'],
        },
    }, indent=2))
    print(f'\nwrote {out_csv}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
