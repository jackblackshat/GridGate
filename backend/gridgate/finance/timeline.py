"""Monthly model timeline.

Period ``t`` (0-based) runs from the first to the last day of the month that is
``t`` months after the valuation date. Cash flows are dated at period end.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np


def add_months(d: date, n: int) -> date:
    y = d.year + (d.month - 1 + n) // 12
    m = (d.month - 1 + n) % 12 + 1
    return date(y, m, 1)


def month_end(d: date) -> date:
    return add_months(date(d.year, d.month, 1), 1) - timedelta(days=1)


@dataclass
class Timeline:
    start: date
    dev_months: int
    con_months: int
    ops_months: int
    period_start: list[date] = field(init=False)
    period_end: list[date] = field(init=False)

    def __post_init__(self) -> None:
        self.period_start = [add_months(self.start, t) for t in range(self.n)]
        self.period_end = [month_end(d) for d in self.period_start]

    @property
    def n(self) -> int:
        return self.dev_months + self.con_months + self.ops_months

    @property
    def con_start(self) -> int:
        return self.dev_months

    @property
    def cod_index(self) -> int:
        return self.dev_months + self.con_months

    @property
    def cod_date(self) -> date:
        return add_months(self.start, self.cod_index)

    @property
    def ntp_date(self) -> date:
        return add_months(self.start, self.dev_months)

    @property
    def t(self) -> np.ndarray:
        return np.arange(self.n, dtype=float)

    @property
    def is_dev(self) -> np.ndarray:
        return self.t < self.dev_months

    @property
    def is_con(self) -> np.ndarray:
        return (self.t >= self.dev_months) & (self.t < self.cod_index)

    @property
    def is_ops(self) -> np.ndarray:
        return self.t >= self.cod_index

    @property
    def ops_index(self) -> np.ndarray:
        """Months since COD for operating periods, -1 otherwise."""
        idx = np.arange(self.n) - self.cod_index
        return np.where(idx >= 0, idx, -1)

    @property
    def op_year(self) -> np.ndarray:
        """Operating year (1-based) for operating periods, 0 otherwise."""
        oi = self.ops_index
        return np.where(oi >= 0, oi // 12 + 1, 0)

    def phase_labels(self) -> list[str]:
        return ["development" if d else "construction" if c else "operations"
                for d, c in zip(self.is_dev, self.is_con, strict=True)]
