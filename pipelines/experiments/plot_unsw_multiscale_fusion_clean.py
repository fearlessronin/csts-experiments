from __future__ import annotations

import json
import numpy as np

from pipelines.common import repo_path
from pipelines.experiments.figure_utils import new_figure, finish_axes, save_publication_figure

COLORS = ['#9ECAE1', '#3182BD', '#74C476', '#FD8D3C', '#9E9AC8']


def main() -> None:
    fusion_path = repo_path('data', 'artifacts', 'unsw_nb15', 'reports', 'unsw_multiscale_fusion_metrics_clean_splits.json')
    scale_path = repo_path('data', 'artifacts', 'unsw_nb15', 'reports', 'unsw_scale_sensitivity_summary_clean_splits.json')
    fusion = json.loads(fusion_path.read_text(encoding='utf-8'))
    scale_summary = json.loads(scale_path.read_text(encoding='utf-8'))

    informative_scale = scale_summary['best_informative_macrostate_scale']
    informative_row = next(row for row in scale_summary['scale_rows'] if row['scale_seconds'] == informative_scale)

    labels = ['Baseline', 'Best single', 'Max fusion', 'Mean fusion', 'Stacked fusion']
    values = [
        informative_row['best_baseline_auprc'],
        informative_row['best_macro_auprc'],
        fusion['fusion_results']['score_max_fusion']['auprc'],
        fusion['fusion_results']['score_mean_fusion']['auprc'],
        fusion['fusion_results']['stacked_logreg_fusion']['auprc'],
    ]

    fig, ax = new_figure(size=(3.45, 2.5))
    y = np.arange(len(labels))
    bars = ax.barh(y, values, color=COLORS, edgecolor='black', linewidth=0.3)
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.invert_yaxis()
    ax.set_xlim(0.90, 0.98)
    finish_axes(ax, xlabel='AUPRC', ylabel='Method')

    for bar, value in zip(bars, values):
        ax.text(min(value + 0.0012, 0.979), bar.get_y() + bar.get_height() / 2.0, f'{value:.3f}', va='center', ha='left', fontsize=6)

    save_publication_figure(fig, repo_path('results', 'cyber_dynamics_1', 'plots', 'unsw_multiscale_fusion_comparison_clean_splits.png'))


if __name__ == '__main__':
    main()
