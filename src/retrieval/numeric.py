"""Floating-point summation with a fixed order (Controlled Retrieval Specification 8.3, 10, 17).

The specification fixes binary64 arithmetic and, for LEX-1, an explicit summation order. Python's built-in ``sum`` is **not**
a fixed-order binary64 sum: since Python 3.12 it uses compensated (Neumaier) summation for floats, so the same code gives
different last bits under Python 3.11 and 3.13 (``sum([0.1] * 10)`` is ``1.0`` on 3.13 and ``0.9999999999999999`` on 3.11).
Every float sum of the instrument therefore goes through ``sequential_sum``: plain left-to-right IEEE-754 binary64
accumulation starting from ``0.0``, identical in every Python version.
"""
from __future__ import annotations

from collections.abc import Iterable


def sequential_sum(values: Iterable[float]) -> float:
    """Left-to-right binary64 accumulation, ``((0.0 + v0) + v1) + ...``."""
    total = 0.0
    for value in values:
        total += value
    return total
