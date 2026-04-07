from __future__ import annotations

import json
import numpy as np

from pipelines.common import repo_path
from pipelines.experiments.figure_utils import annotate_selected_bars, finish_axes, new_figure, save_publication_figure

COLORS = ['#9ECAE1', '#3182BD', '#74C476', '#FD8D3C', '#9E9AC8']


def main() -> None:
    fusion_path = repo_path('data', 'artifacts', 'unsw_nb15', 'reports', 'unsw_multiscale_fusion_metrics_clean_splits.json')
    scale_path = repo_path('data', 'artifacts', 'unsw_nb15', 'reports', 'unsw_scale_sensitivity_summary_clean_splits.json')
    fusion = json.loads(fusion_path.read_text(encoding='utf-8'))
    scale_summary = json.loads(scale_path.read_text(encoding='utf-8'))

    informative_scale = scale_summary['best_informative_macrostate_scale']
    informative_row = next(row for row in scale_summary['scale_rows'] if row['scale_seconds'] == informative_scale)

    labels = ['Best baseline', 'Best single-scale\nmacrostate', 'Max fusion', 'Mean fusion', 'Stacked fusion']
    values = [
        informative_row['best_baseline_auprc'],
        informative_row['best_macro_auprc'],
        fusion['fusion_results']['score_max_fusion']['auprc'],
        fusion['fusion_results']['score_mean_fusion']['auprc'],
        fusion['fusion_results']['stacked_logreg_fusion']['auprc'],
    ]

    fig, ax = new_figure(size=(3.45, 2.7))
    x = np.arange(len(labels))
    bars = ax.bar(x, values, color=COLORS, edgecolor='black', linewidth=0.3)
    annotate_selected_bars(ax, bars, fmt='{:.3f}', fontsize=5, dy=0.0025)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylim(0.90, 0.98)
    finish_axes(ax, xlabel='Method', ylabel='AUPRC')
    save_publication_figure(fig, repo_path('results', 'cyber_dynamics_1', 'plots', 'unsw_multiscale_fusion_comparison_clean_splits.png'))


if __name__ == '__main__':
    main()
