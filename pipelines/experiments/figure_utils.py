from __future__ import annotations

"""Small matplotlib helpers for publication-ready Cyber Dynamics figures."""

from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

IEEE_SINGLE_COLUMN = (3.45, 2.45)
IEEE_WIDE_COLUMN = (3.45, 2.85)
IEEE_TALL_COLUMN = (3.45, 3.1)
DEFAULT_DPI = 300


def apply_publication_style() -> None:
    plt.rcParams.update({
        'font.size': 8,
        'axes.labelsize': 8,
        'axes.titlesize': 8,
        'xtick.labelsize': 7,
        'ytick.labelsize': 7,
        'legend.fontsize': 7,
        'axes.linewidth': 0.8,
        'lines.linewidth': 1.2,
        'lines.markersize': 4,
        'figure.dpi': DEFAULT_DPI,
        'savefig.dpi': DEFAULT_DPI,
    })


def new_figure(size: tuple[float, float] = IEEE_WIDE_COLUMN):
    apply_publication_style()
    fig, ax = plt.subplots(figsize=size)
    return fig, ax


def place_legend(ax, *, loc: str = 'best', ncol: int = 1, frameon: bool = False):
    legend = ax.legend(loc=loc, ncol=ncol, frameon=frameon, handlelength=1.4, borderaxespad=0.3)
    return legend


def annotate_selected_bars(ax, bars, *, fmt: str = '{:.3f}', fontsize: int = 6, dy: float = 0.004):
    for bar in bars:
        height = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2.0, height + dy, fmt.format(height), ha='center', va='bottom', fontsize=fontsize)


def finish_axes(ax, *, xlabel: str, ylabel: str, rotate_xticks: int | None = None):
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.grid(axis='y', linestyle='--', linewidth=0.5, alpha=0.35)
    if rotate_xticks is not None:
        for label in ax.get_xticklabels():
            label.set_rotation(rotate_xticks)
            label.set_ha('right')


def save_publication_figure(fig, output_path: str | Path) -> None:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(pad=0.3)
    fig.savefig(output, dpi=DEFAULT_DPI, bbox_inches='tight', facecolor='white')
    plt.close(fig)
