from __future__ import annotations

import json
import numpy as np

from pipelines.common import repo_path
from pipelines.experiments.figure_utils import annotate_selected_bars, finish_axes, new_figure, place_legend, save_publication_figure

COLORS = ['#4C78A8', '#E45756']


def main() -> None:
    summary_path = repo_path('data', 'artifacts', 'cic_ids2017', 'reports', 'cic_30s_vs_60s_summary.json')
    summary = json.loads(summary_path.read_text(encoding='utf-8'))
    rows = summary['comparison_rows']
    scales = [f"{row['scale_seconds']}s" for row in rows]
    baseline = [row['best_baseline_auprc'] for row in rows]
    macro = [row['best_ablation_auprc'] for row in rows]

    fig, ax = new_figure(size=(3.2, 2.55))
    x = np.arange(len(scales))
    width = 0.34
    bars1 = ax.bar(x - width / 2, baseline, width=width, label='Best baseline', color=COLORS[0], edgecolor='black', linewidth=0.3)
    bars2 = ax.bar(x + width / 2, macro, width=width, label='Best macrostate', color=COLORS[1], edgecolor='black', linewidth=0.3)
    annotate_selected_bars(ax, bars1, fmt='{:.3f}', fontsize=6, dy=0.002)
    annotate_selected_bars(ax, bars2, fmt='{:.3f}', fontsize=6, dy=0.002)

    ax.set_xticks(x)
    ax.set_xticklabels(scales)
    ax.set_ylim(0.72, 0.81)
    finish_axes(ax, xlabel='Window scale', ylabel='AUPRC')
    place_legend(ax, loc='upper left')
    save_publication_figure(fig, repo_path('results', 'cyber_dynamics_1', 'plots', 'cic_30s_vs_60s_comparison.png'))


if __name__ == '__main__':
    main()
