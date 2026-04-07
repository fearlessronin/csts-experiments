from __future__ import annotations

import numpy as np
import pyarrow.dataset as ds
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

from pipelines.common import repo_path
from pipelines.experiments.figure_utils import finish_axes, new_figure, place_legend, save_publication_figure

EXCLUDE = {'window_id', 'scale_seconds', 'binary_label', 'primary_attack_category'}


def main() -> None:
    macro_path = repo_path('data', 'derived', 'unsw_nb15', 'macrostates', 'macrostates.parquet')
    table = ds.dataset(macro_path, format='parquet').to_table(filter=ds.field('scale_seconds') == 60)
    rows = table.to_pylist()
    feature_cols = [name for name in table.schema.names if name not in EXCLUDE]
    x = np.asarray([[0.0 if row.get(col) is None else float(row[col]) for col in feature_cols] for row in rows], dtype=float)
    y = np.asarray([int(row['binary_label']) for row in rows], dtype=int)

    scaler = StandardScaler()
    x_scaled = scaler.fit_transform(x)
    pca = PCA(n_components=2, random_state=7)
    points = pca.fit_transform(x_scaled)

    fig, ax = new_figure(size=(3.45, 2.8))
    benign = y == 0
    malicious = y == 1
    ax.scatter(points[benign, 0], points[benign, 1], s=5, alpha=0.28, color='#4C78A8', label='Benign', linewidths=0)
    ax.scatter(points[malicious, 0], points[malicious, 1], s=5, alpha=0.28, color='#E45756', label='Malicious', linewidths=0)
    xlabel = f"PC1 ({pca.explained_variance_ratio_[0] * 100:.1f}%)"
    ylabel = f"PC2 ({pca.explained_variance_ratio_[1] * 100:.1f}%)"
    finish_axes(ax, xlabel=xlabel, ylabel=ylabel)
    place_legend(ax, loc='upper right', ncol=1)
    save_publication_figure(fig, repo_path('results', 'cyber_dynamics_1', 'plots', 'unsw_macrostate_pca_60s.png'))


if __name__ == '__main__':
    main()
