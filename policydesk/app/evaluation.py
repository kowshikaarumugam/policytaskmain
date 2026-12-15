from __future__ import annotations

import math


def recall_at_k(expected: list[str], results: list[list[str]], k: int) -> float:
    """Fraction of queries where the expected item appears in the top k results."""
    if len(expected) != len(results):
        raise ValueError("expected and results must have the same length")
    if not expected or k <= 0:
        return 0.0

    hits = sum(
        1 for target, ranked in zip(expected, results) if target in ranked[:k]
    )
    return hits / len(expected)


def mean_reciprocal_rank(expected: list[str], results: list[list[str]]) -> float:
    """Average 1 / rank (1-indexed) of the expected item in each result list."""
    if len(expected) != len(results):
        raise ValueError("expected and results must have the same length")
    if not expected:
        return 0.0

    total = 0.0
    for target, ranked in zip(expected, results):
        for position, item in enumerate(ranked, start=1):
            if item == target:
                total += 1.0 / position
                break
    return total / len(expected)


def precision_recall_f1(
    truth: list[str], guess: list[str], label: str
) -> tuple[float, float, float]:
    """Compute (precision, recall, f1) for a specific target class label."""
    if len(truth) != len(guess):
        raise ValueError("truth and guess must have the same length")

    tp = sum(1 for t, g in zip(truth, guess) if t == label and g == label)
    fp = sum(1 for t, g in zip(truth, guess) if t != label and g == label)
    fn = sum(1 for t, g in zip(truth, guess) if t == label and g != label)

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (
        (2.0 * precision * recall) / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )
    return (precision, recall, f1)


def percentile(values: list[float], percent: float) -> float:
    """Compute interpolated percentile (0..100) for a list of numeric values."""
    if not values:
        return 0.0
    if percent < 0.0 or percent > 100.0:
        raise ValueError("percent must be between 0 and 100")

    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])

    rank = (percent / 100.0) * (len(ordered) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return float(ordered[low])
    weight = rank - low
    return float(ordered[low] * (1.0 - weight) + ordered[high] * weight)
