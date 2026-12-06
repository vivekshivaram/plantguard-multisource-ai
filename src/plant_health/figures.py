"""Static report figures (matplotlib) with a consistent, colour-blind-safe style.

Experiments use fixed categorical slots (E1 blue, E2 orange, E3 aqua, E4
yellow), so an experiment keeps its colour in every chart. Confusion matrices
use a single-hue sequential scale. Values are printed on bars so identity and
magnitude never depend on colour alone.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

if "ipykernel" not in sys.modules:  # headless scripts; notebooks keep inline plots
    matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

EXPERIMENT_COLORS = {"E1": "#257de0", "E2": "#f47230", "E3": "#00b894", "E4": "#f2a600"}
TEXT, MUTED, GRID = "#191919", "#666666", "#e5e5e5"
SHORT = {
    "Apple___Apple_scab": "Apple scab", "Grape___Black_rot": "Grape black rot",
    "Potato___Early_blight": "Potato early blight", "Potato___Late_blight": "Potato late blight",
    "Tomato___Early_blight": "Tomato early blight", "Tomato___Late_blight": "Tomato late blight",
}


def _style(axis) -> None:
    axis.spines[["top", "right"]].set_visible(False)
    axis.spines[["left", "bottom"]].set_color(MUTED)
    axis.tick_params(colors=MUTED, labelcolor=TEXT)
    axis.yaxis.grid(True, color=GRID, linewidth=0.8)
    axis.set_axisbelow(True)


def save(figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(figure)


def grouped_bars(values: dict[str, dict[str, float]], groups: list[str], title: str, ylabel: str,
                 path: Path, errors: dict[str, dict[str, float]] | None = None) -> None:
    """values[experiment][group] -> bar height; one colour per experiment."""
    experiments = list(values)
    width = 0.8 / len(experiments)
    figure, axis = plt.subplots(figsize=(1.9 * len(groups) + 2, 4))
    for index, experiment in enumerate(experiments):
        x = np.arange(len(groups)) + (index - (len(experiments) - 1) / 2) * width
        heights = [values[experiment].get(group, np.nan) for group in groups]
        err = [errors[experiment].get(group, np.nan) for group in groups] if errors else None  # NaN: no error bar
        bars = axis.bar(x, heights, width * 0.92, color=EXPERIMENT_COLORS.get(experiment, MUTED),
                        label=experiment, yerr=err, capsize=3, error_kw={"ecolor": MUTED, "lw": 1})
        for bar, height in zip(bars, heights):
            if not np.isnan(height):
                axis.text(bar.get_x() + bar.get_width() / 2, height + 0.01, f"{height:.2f}",
                          ha="center", va="bottom", fontsize=7, color=TEXT)
    axis.set_xticks(np.arange(len(groups)), groups)
    axis.set_ylim(0, 1.08)
    axis.set_ylabel(ylabel, color=TEXT)
    axis.set_title(title, color=TEXT, loc="left", fontsize=11)
    axis.legend(frameon=False, ncol=len(experiments), loc="upper left", bbox_to_anchor=(0, -0.1))
    _style(axis)
    save(figure, path)


def confusion(matrix: np.ndarray, classes: list[str], title: str, path: Path) -> None:
    """Row-normalised confusion matrix with counts and row percentages."""
    totals = matrix.sum(axis=1, keepdims=True)
    share = np.divide(matrix, totals, out=np.zeros_like(matrix, dtype=float), where=totals > 0)
    figure, axis = plt.subplots(figsize=(6.2, 5.4))
    axis.imshow(share, cmap="Blues", vmin=0, vmax=1)
    labels = [SHORT.get(name, name) for name in classes]
    axis.set_xticks(range(len(classes)), labels, rotation=35, ha="right", fontsize=8)
    axis.set_yticks(range(len(classes)), labels, fontsize=8)
    for i in range(len(classes)):
        for j in range(len(classes)):
            if matrix[i, j]:
                axis.text(j, i, f"{matrix[i, j]}\n{share[i, j]:.0%}", ha="center", va="center", fontsize=7,
                          color="white" if share[i, j] > 0.55 else TEXT)
    axis.set_xlabel("Predicted class", color=TEXT)
    axis.set_ylabel("True class", color=TEXT)
    axis.set_title(title, color=TEXT, loc="left", fontsize=10)
    save(figure, path)


def history(histories: dict[str, list[dict]], path: Path) -> None:
    """Validation macro F1 per epoch for each experiment (final runs)."""
    figure, axis = plt.subplots(figsize=(7, 3.6))
    for experiment, rows in histories.items():
        epochs = [int(row["epoch"]) for row in rows]
        scores = [float(row["val_macro_f1"]) for row in rows]
        axis.plot(epochs, scores, color=EXPERIMENT_COLORS.get(experiment, MUTED), linewidth=2,
                  marker="o", markersize=4, label=experiment)
        axis.annotate(experiment, (epochs[-1], scores[-1]), xytext=(4, 0), textcoords="offset points",
                      fontsize=8, color=TEXT, va="center")
    axis.set_xlabel("Epoch (first 2 = head only, then full fine-tuning)", color=TEXT)
    axis.set_ylabel("Validation macro F1", color=TEXT)
    axis.set_title("Training curves", color=TEXT, loc="left", fontsize=11)
    axis.legend(frameon=False, ncol=4, loc="lower right")
    _style(axis)
    save(figure, path)


def image_grid(images: list[np.ndarray], captions: list[str], title: str, path: Path, columns: int = 4) -> None:
    rows = max(1, int(np.ceil(len(images) / columns)))
    figure, axes = plt.subplots(rows, columns, figsize=(3 * columns, 3.3 * rows), layout="constrained")
    for axis in np.atleast_1d(axes).ravel():
        axis.axis("off")
    for axis, image, caption in zip(np.atleast_1d(axes).ravel(), images, captions):
        axis.imshow(image)
        axis.set_title(caption, fontsize=7, color=TEXT)
    figure.suptitle(title, fontsize=11, color=TEXT)
    save(figure, path)


def paired_strip(originals: list[np.ndarray], overlays: list[np.ndarray], captions: list[str], path: Path) -> None:
    """Two rows for slides: each photo as the model sees it (top) and with its Grad-CAM heat map (bottom)."""
    columns = len(originals)
    figure, axes = plt.subplots(2, columns, figsize=(3 * columns, 6.9), layout="constrained")
    axes = np.atleast_2d(axes)
    for column, (original, heat, caption) in enumerate(zip(originals, overlays, captions)):
        axes[0, column].imshow(original)
        axes[0, column].set_title(caption, fontsize=11, color=TEXT)
        axes[1, column].imshow(heat)
    for axis in axes.ravel():
        axis.set_xticks([])
        axis.set_yticks([])
        for spine in axis.spines.values():
            spine.set_visible(False)
    axes[0, 0].set_ylabel("Photo (model input)", fontsize=12, color=TEXT)
    axes[1, 0].set_ylabel("Grad-CAM (red = most influence)", fontsize=12, color=TEXT)
    save(figure, path)
