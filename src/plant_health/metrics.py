"""Classification metrics with explicit handling of undefined values.

Definitions (K classes, confusion matrix C with rows = true, columns = predicted):

* precision_k = C[k, k] / sum_i C[i, k]        (undefined if class k is never predicted)
* recall_k    = C[k, k] / sum_j C[k, j]        (undefined if class k has no samples)
* F1_k        = 2 * precision_k * recall_k / (precision_k + recall_k)
* accuracy    = trace(C) / sum(C)
* macro F1    = mean of F1_k over classes with support > 0
* balanced accuracy = mean of recall_k over classes with support > 0

Undefined precision (no predictions of a supported class) is scored 0 inside
F1 and reported as ``nan`` in the per-class table, so a model that never
predicts a class is penalised rather than silently skipped. Classes without
support in the evaluated subset are excluded from the macro averages and the
denominator is reported as ``classes_with_support``.
"""

from __future__ import annotations

import numpy as np


def confusion_matrix(y_true, y_pred, num_classes: int) -> np.ndarray:
    matrix = np.zeros((num_classes, num_classes), dtype=np.int64)
    np.add.at(matrix, (np.asarray(y_true, dtype=int), np.asarray(y_pred, dtype=int)), 1)
    return matrix


def per_class(matrix: np.ndarray) -> dict[str, np.ndarray]:
    true_positive = np.diag(matrix).astype(float)
    support = matrix.sum(axis=1).astype(float)
    predicted = matrix.sum(axis=0).astype(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        precision = np.where(predicted > 0, true_positive / predicted, np.nan)
        recall = np.where(support > 0, true_positive / support, np.nan)
        p, r = np.nan_to_num(precision), np.nan_to_num(recall)
        f1 = np.where(support > 0, np.where(p + r > 0, 2 * p * r / (p + r), 0.0), np.nan)
    return {"precision": precision, "recall": recall, "f1": f1, "support": support.astype(int)}


def summarize(y_true, y_pred, num_classes: int) -> dict[str, float]:
    """Overall metrics for one evaluation set."""
    matrix = confusion_matrix(y_true, y_pred, num_classes)
    table = per_class(matrix)
    supported = table["support"] > 0
    total = matrix.sum()
    return {
        "n": int(total),
        "accuracy": float(np.trace(matrix) / total) if total else float("nan"),
        "macro_f1": float(np.mean(table["f1"][supported])) if supported.any() else float("nan"),
        "balanced_accuracy": float(np.mean(table["recall"][supported])) if supported.any() else float("nan"),
        "macro_precision": (float(np.mean(np.nan_to_num(table["precision"][supported])))
                            if supported.any() else float("nan")),
        "classes_with_support": int(supported.sum()),
    }


def per_class_rows(y_true, y_pred, class_names: list[str]) -> list[dict]:
    """Per-class precision / recall / F1 / support rows for CSV export."""
    table = per_class(confusion_matrix(y_true, y_pred, len(class_names)))
    return [{"class": name, "precision": table["precision"][k], "recall": table["recall"][k],
             "f1": table["f1"][k], "support": int(table["support"][k])}
            for k, name in enumerate(class_names)]


def top_confusions(y_true, y_pred, class_names: list[str], limit: int = 10) -> list[dict]:
    """Most frequent (true -> predicted) error pairs."""
    matrix = confusion_matrix(y_true, y_pred, len(class_names))
    np.fill_diagonal(matrix, 0)
    pairs = [(matrix[i, j], i, j) for i in range(len(class_names)) for j in range(len(class_names)) if matrix[i, j]]
    pairs.sort(reverse=True)
    return [{"true": class_names[i], "predicted": class_names[j], "count": int(count)}
            for count, i, j in pairs[:limit]]
