from __future__ import annotations

import json
import numpy as np

from pipelines.common import repo_path
from pipelines.experiments.figure_utils import annotate_selected_bars, finish_axes, new_figure, save_publication_figure

STAGE_ORDER = ['H_only', 'A_plus_H', 'A_H_V', 'A_H_S_V', 'full_A_H_S_V_P_D']
STAGE_LABELS = ['H', 'A+H', 'A+H+V', 'A+H+S+V', 'Full']
SCALES = [30, 60, 300, 900]
COLORS = ['#4C78A8', '#F58518', '#54A24B', '#E45756']


def main() -> None:
    report_path = repo_path('data', 'artifacts', 'unsw_nb15', 'reports', 'unsw_ablation_metrics_clean_splits.json')
    report = json.loads(report_path.read_text(encoding='utf-8'))

    fig, ax = new_figure(size=(3.45, 3.1))
    x = np.arange(len(STAGE_ORDER))
    width = 0.18
    for idx, scale in enumerate(SCALES):
        scale_data = report['per_scale'][str(scale)]['ablations']
        values = [scale_data[stage]['auprc'] for stage in STAGE_ORDER]
        offset = (idx - 1.5) * width
        bars = ax.bar(x + offset, values, width=width, label=f'{scale}s', color=COLORS[idx], edgecolor='black', linewidth=0.3)
        if scale in (30, 60):
            annotate_selected_bars(ax, bars, fmt='{:.3f}', fontsize=5, dy=0.003)

    ax.set_xticks(x)
    ax.set_xticklabels(STAGE_LABELS)
    ax.set_ylim(0.75, 1.01)
    finish_axes(ax, xlabel='Ablation stage', ylabel='AUPRC')
    ax.legend(loc='lower center', bbox_to_anchor=(0.5, 1.02), ncol=4, frameon=False, handlelength=1.2, columnspacing=1.0, borderaxespad=0.2)
    save_publication_figure(fig, repo_path('results', 'cyber_dynamics_1', 'plots', 'unsw_ablation_by_scale_clean_splits.png'))


if __name__ == '__main__':
    main()
