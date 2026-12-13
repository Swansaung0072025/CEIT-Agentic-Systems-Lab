"""Lightweight evaluation helpers: real assertions over real measurements.

Used by project tests to verify improvements without fabricating numbers.
"""
from __future__ import annotations

import statistics
from typing import Sequence


def mean(values: Sequence[float]) -> float | None:
    values = [float(v) for v in values]
    return statistics.mean(values) if values else None


def latency_improvement(before: Sequence[float], after: Sequence[float], min_pct: float = 5.0) -> dict:
    """Compare two latency sample lists. Returns measured deltas, never claims."""
    b = mean(before)
    a = mean(after)
    result = {"before_mean_ms": b, "after_mean_ms": a, "improvement_pct": None, "significant": False}
    if b is None or a is None or b <= 0:
        return result
    result["improvement_pct"] = (b - a) / b * 100.0
    result["significant"] = result["improvement_pct"] >= min_pct
    return result


def results_equivalent(a: list, b: list) -> bool:
    """Check that two query result sets preserve expected rows (order-insensitive)."""
    return sorted(a) == sorted(b)