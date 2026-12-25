"""One shared look for every figure, and one place that saves them."""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from gtperf.config import REPORTS_DIR

FIGURES_DIR = REPORTS_DIR / "figures"

# Always used in this order: neighbours stay apart for colour-blind readers.
BLUE, ORANGE, TEAL = "#257de0", "#f47230", "#00b894"
GRAY = "#c4c4c4"  # for what has no result yet
TEXT, SOFT_TEXT, GRID = "#191919", "#666666", "#e6e6e6"

STYLE = {
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "font.size": 11,
    "text.color": TEXT,
    "axes.labelcolor": SOFT_TEXT,
    "axes.edgecolor": GRID,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "axes.axisbelow": True,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "xtick.color": SOFT_TEXT,
    "ytick.color": TEXT,
    "legend.framealpha": 1,
    "legend.edgecolor": "white",
}


def new_figure(
    title: str, subtitle: str, size: tuple[float, float] = (9, 4.8)
) -> tuple[Figure, Axes]:
    """An empty figure in the shared style, with the finding as its title."""
    plt.rcParams.update(STYLE)
    fig, ax = plt.subplots(figsize=size, layout="constrained")
    fig.get_layout_engine().set(rect=(0, 0, 1, 0.85))  # room for the two titles
    fig.text(0.01, 0.97, title, va="top", fontsize=14, fontweight="bold")
    fig.text(0.01, 0.9, subtitle, va="top", color=SOFT_TEXT)
    return fig, ax


def save_figure(fig: Figure, name: str) -> Path:
    """Save as PNG in reports/figures and return the file path."""
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    path = FIGURES_DIR / f"{name}.png"
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)
    return path
