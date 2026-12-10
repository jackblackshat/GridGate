"""Date-based discounting and return metrics.

Day count: Actual/365 from the first cash-flow reference date, matching
Excel's XNPV / XIRR so the workbook reproduces these numbers.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

import numpy as np
from scipy.optimize import brentq


def year_fractions(dates: Sequence[date], ref: date) -> np.ndarray:
    return np.array([(d - ref).days / 365.0 for d in dates])


def xnpv(rate: float, cash_flows: Sequence[float] | np.ndarray, dates: Sequence[date],
         ref: date | None = None) -> float:
    """Excel-compatible XNPV: discounted to ``ref`` (default: first date)."""
    if rate <= -1:
        raise ValueError("Discount rate must be greater than -100%")
    ref = ref or dates[0]
    yf = year_fractions(dates, ref)
    return float(np.sum(np.asarray(cash_flows, dtype=float) / (1 + rate) ** yf))


def xirr(cash_flows: Sequence[float], dates: Sequence[date]) -> float | None:
    """Excel-compatible XIRR. Returns None when no sign change / no root.

    Searches a bracketed interval rather than Newton iteration so the result is
    deterministic; for unconventional cash flows with several roots the lowest
    root above -99% is returned and should be read with care.
    """
    cf = np.asarray(cash_flows, dtype=float)
    if not (np.any(cf > 0) and np.any(cf < 0)):
        return None
    ref = dates[0]

    def f(r: float) -> float:
        return xnpv(r, cf, dates, ref)

    grid = [-0.99, -0.9, -0.5, -0.2, 0.0, 0.05, 0.1, 0.2, 0.35, 0.5, 1.0, 2.0, 5.0, 10.0]
    vals = [f(r) for r in grid]
    for (a, fa), (b, fb) in zip(zip(grid[:-1], vals[:-1], strict=True), zip(grid[1:], vals[1:], strict=True),
                                strict=True):
        if fa == 0:
            return a
        if fa * fb < 0:
            return float(brentq(f, a, b, xtol=1e-12, maxiter=500))
    return None


def moic(cash_flows: Sequence[float]) -> float | None:
    cf = np.asarray(cash_flows, dtype=float)
    invested = -cf[cf < 0].sum()
    if invested <= 0:
        return None
    return float(cf[cf > 0].sum() / invested)
