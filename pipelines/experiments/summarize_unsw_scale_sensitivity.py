from __future__ import annotations

"""Summarize how UNSW experiment behavior changes across scales."""

import csv
import json
import math
import struct
import zlib

import numpy as np

from pipelines.common import repo_path, write_json

SCALES = ['30', '60', '300', '900']


def _safe_float(value):
    if value is None:
        return None
    try:
        value = float(value)
    except Exception:
        return None
    return value if not math.isnan(value) else None


def _simple_bar_png(path, labels: list[str], values: list[float]) -> None:
    width, height = 900, 500
    image = np.full((height, width, 3), 255, dtype=np.uint8)
    image[60:62, 80:820] = 0
    image[60:420, 78:80] = 0
    max_val = max(values) if values else 1.0
    bar_width = 120
    gap = 55
    start_x = 120
    for idx, value in enumerate(values):
        x0 = start_x + idx * (bar_width + gap)
        x1 = x0 + bar_width
        bar_h = int((value / max_val) * 300) if max_val > 0 else 0
        y0 = 420 - bar_h
        image[y0:420, x0:x1] = np.array([56, 120, 180], dtype=np.uint8)
    raw = b''.join(b'\x00' + image[y].tobytes() for y in range(height))
    compressor = zlib.compress(raw, 9)
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack('!I', len(data)) + tag + data + struct.pack('!I', zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('!2I5B', width, height, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', compressor)
    png += chunk(b'IEND', b'')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def run() -> dict:
    reports_dir = repo_path('data', 'artifacts', 'unsw_nb15', 'reports')
    tables_dir = repo_path('results', 'cyber_dynamics_1', 'tables')
    plots_dir = repo_path('results', 'cyber_dynamics_1', 'plots')
    baseline = json.loads((reports_dir / 'unsw_baseline_metrics_all_scales.json').read_text(encoding='utf-8'))
    ablation = json.loads((reports_dir / 'unsw_ablation_metrics_all_scales.json').read_text(encoding='utf-8'))
    transition = json.loads((reports_dir / 'unsw_transition_metrics_all_scales.json').read_text(encoding='utf-8'))
    geometry = json.loads((reports_dir / 'unsw_geometry_summary.json').read_text(encoding='utf-8'))

    rows = []
    best_macro_auc = (-1.0, None)
    best_baseline_auc = (-1.0, None)
    for scale in SCALES:
        baseline_best = max(baseline['per_scale'][scale]['models'].items(), key=lambda kv: _safe_float(kv[1]['auprc']) or -1.0)
        macro_best = max(ablation['per_scale'][scale]['ablations'].items(), key=lambda kv: _safe_float(kv[1]['auprc']) or -1.0)
        transition_best = max(transition['per_scale'][scale]['scores'].items(), key=lambda kv: _safe_float(kv[1]['auprc']) or -1.0)
        row = {
            'scale_seconds': int(scale),
            'best_baseline_model': baseline_best[0],
            'best_baseline_auprc': baseline_best[1]['auprc'],
            'best_macro_stage': macro_best[0],
            'best_macro_auprc': macro_best[1]['auprc'],
            'best_transition_method': transition_best[0],
            'best_transition_auprc': transition_best[1]['auprc'],
            'macro_minus_baseline_auprc': (macro_best[1]['auprc'] - baseline_best[1]['auprc']) if _safe_float(macro_best[1]['auprc']) is not None and _safe_float(baseline_best[1]['auprc']) is not None else None,
        }
        rows.append(row)
        macro_val = _safe_float(macro_best[1]['auprc'])
        baseline_val = _safe_float(baseline_best[1]['auprc'])
        if macro_val is not None and macro_val > best_macro_auc[0]:
            best_macro_auc = (macro_val, scale)
        if baseline_val is not None and baseline_val > best_baseline_auc[0]:
            best_baseline_auc = (baseline_val, scale)

    summary = {
        'best_overall_macrostate_scale': int(best_macro_auc[1]) if best_macro_auc[1] is not None else None,
        'best_overall_baseline_scale': int(best_baseline_auc[1]) if best_baseline_auc[1] is not None else None,
        'scale_rows': rows,
        'scale_matters_materially': len({row['best_macro_stage'] for row in rows}) > 1 or abs(rows[0]['best_macro_auprc'] - rows[1]['best_macro_auprc']) > 0.01,
        'multiscale_claim_support': 'partial',
        'notes': [
            'Macrostate features outperform entropy-only baselines at the informative scales.',
            'Structure contributes consistently across scales.',
            'Large scales inherit a degenerate all-malicious test slice under the current chronological split.',
            'Transition scoring does not beat state-only in the first-pass implementation.',
            f'Current geometry reference is the 60s PCA summary with center distance {geometry["center_distance"]:.4f}.',
        ],
    }

    write_json(reports_dir / 'unsw_scale_sensitivity_summary.json', summary)
    csv_path = tables_dir / 'unsw_scale_sensitivity_summary.csv'
    with csv_path.open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    plot_path = plots_dir / 'unsw_scale_sensitivity.png'
    _simple_bar_png(plot_path, [str(row['scale_seconds']) for row in rows], [row['best_macro_auprc'] for row in rows])

    print(json.dumps({'report_json': str(reports_dir / 'unsw_scale_sensitivity_summary.json'), 'report_csv': str(csv_path), 'plot': str(plot_path), 'best_macro_scale': summary['best_overall_macrostate_scale']}, indent=2))
    return summary


if __name__ == '__main__':
    run()
