"""Pure-Python statistical evaluation metrics for LLM judge calibration, L1 error detection, and RAG retrieval."""

from __future__ import annotations

import math
from collections import Counter

CEFR_ORDER = {"A1": 0, "A2": 1, "B1": 2, "B2": 3, "C1": 4, "C2": 5}


def pearson_r(xs: list[float], ys: list[float]) -> float:
    """Compute Pearson correlation coefficient between two numeric series."""
    n = len(xs)
    if n < 2 or n != len(ys):
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    den_x = math.sqrt(sum((x - mx) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - my) ** 2 for y in ys))
    if den_x == 0.0 or den_y == 0.0:
        return 0.0
    return round(num / (den_x * den_y), 4)


def mean_absolute_error(xs: list[float], ys: list[float]) -> float:
    """Compute Mean Absolute Error (MAE)."""
    if not xs or len(xs) != len(ys):
        return 0.0
    return round(sum(abs(x - y) for x, y in zip(xs, ys, strict=True)) / len(xs), 4)


def cohen_kappa(y_true: list[str], y_pred: list[str]) -> float:
    """Compute unweighted Cohen's kappa for categorical labels (e.g., CEFR bands)."""
    n = len(y_true)
    if n == 0 or n != len(y_pred):
        return 0.0
    p_o = sum(1 for a, b in zip(y_true, y_pred, strict=True) if a == b) / n
    c_true = Counter(y_true)
    c_pred = Counter(y_pred)
    labels = set(c_true) | set(c_pred)
    p_e = sum((c_true[lbl] / n) * (c_pred[lbl] / n) for lbl in labels)
    if p_e >= 1.0:
        return 1.0 if p_o == 1.0 else 0.0
    return round((p_o - p_e) / (1.0 - p_e), 4)


def within_one_cefr_band(y_true: list[str], y_pred: list[str]) -> float:
    """Fraction of predictions within +/- 1 CEFR band of gold label."""
    if not y_true or len(y_true) != len(y_pred):
        return 0.0
    hits = 0
    for t, p in zip(y_true, y_pred, strict=True):
        if abs(CEFR_ORDER.get(t, 1) - CEFR_ORDER.get(p, 1)) <= 1:
            hits += 1
    return round(hits / len(y_true), 4)


def multilabel_prf1(
    y_true_sets: list[set[str]], y_pred_sets: list[set[str]]
) -> tuple[float, float, float]:
    """Compute micro-averaged (precision, recall, f1) across sets of detected error categories."""
    tp = fp = fn = 0
    for truth, pred in zip(y_true_sets, y_pred_sets, strict=True):
        tp += len(truth & pred)
        fp += len(pred - truth)
        fn += len(truth - pred)
    precision = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return round(precision, 4), round(recall, 4), round(f1, 4)


def recall_at_k(ranked_hits: list[bool], k: int) -> float:
    """Return 1.0 if any relevant item appears in the top-k ranked hits, else 0.0."""
    return 1.0 if any(ranked_hits[:k]) else 0.0


def reciprocal_rank(ranked_hits: list[bool]) -> float:
    """Return 1 / rank of the first relevant item (1-indexed), or 0.0 if none."""
    for idx, is_rel in enumerate(ranked_hits, start=1):
        if is_rel:
            return 1.0 / idx
    return 0.0
