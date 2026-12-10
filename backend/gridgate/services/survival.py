"""Survival analysis for interconnection queue risk modeling.

Implements Kaplan-Meier estimator, log-rank test, and competing risks analysis
for modeling project completion/withdrawal probabilities over time.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy import stats
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Project, QueueSnapshot


@dataclass
class SurvivalResult:
    """Result of Kaplan-Meier survival analysis."""

    times: list[float]  # Time points (days)
    survival_prob: list[float]  # S(t) estimates at each time point
    confidence_lower: list[float]  # Lower 95% CI
    confidence_upper: list[float]  # Upper 95% CI
    median_survival: float | None  # Median survival time (50% probability)
    at_risk: list[int]  # Number at risk at each time point
    n_events: int  # Total events observed
    n_censored: int  # Total censored observations

    def to_dict(self) -> dict[str, Any]:
        """Convert to JSON-serializable dict."""
        return {
            "times": self.times,
            "survival_prob": self.survival_prob,
            "confidence_lower": self.confidence_lower,
            "confidence_upper": self.confidence_upper,
            "median_survival": self.median_survival,
            "at_risk": self.at_risk,
            "n_events": self.n_events,
            "n_censored": self.n_censored,
        }


@dataclass
class CompetingRisksResult:
    """Result of competing risks analysis (Aalen-Johansen estimator)."""

    times: list[float]
    # Cumulative incidence functions for each event type
    # Key is event type (1=withdrew, 2=completed), value is CIF at each time
    cumulative_incidence: dict[int, list[float]]
    event_counts: dict[int, int]  # Count by event type

    def to_dict(self) -> dict[str, Any]:
        return {
            "times": self.times,
            "cumulative_incidence": self.cumulative_incidence,
            "event_counts": self.event_counts,
        }


def kaplan_meier(
    durations: list[float],
    events: list[bool],
    confidence: float = 0.95,
) -> SurvivalResult:
    """Non-parametric Kaplan-Meier survival curve estimation.

    For interconnection queues:
    - Duration = days from queue entry to exit (or current date if still active)
    - Event = True if withdrew or completed, False if censored (still active)

    Args:
        durations: Time durations for each observation
        events: Boolean indicating if event occurred (True) or censored (False)
        confidence: Confidence level for intervals (default 0.95)

    Returns:
        SurvivalResult with survival curve data
    """
    if len(durations) != len(events):
        raise ValueError("durations and events must have same length")

    if not durations:
        return SurvivalResult(
            times=[],
            survival_prob=[],
            confidence_lower=[],
            confidence_upper=[],
            median_survival=None,
            at_risk=[],
            n_events=0,
            n_censored=0,
        )

    # Sort by duration
    data = sorted(zip(durations, events), key=lambda x: x[0])
    n = len(data)

    # Get unique event times (only where events occurred)
    event_times = sorted(set(t for t, e in data if e))

    if not event_times:
        # No events - survival is 1 for all time
        return SurvivalResult(
            times=[0.0],
            survival_prob=[1.0],
            confidence_lower=[1.0],
            confidence_upper=[1.0],
            median_survival=None,
            at_risk=[n],
            n_events=0,
            n_censored=n,
        )

    # Kaplan-Meier calculation
    times = [0.0]
    survival = [1.0]
    ci_lower = [1.0]
    ci_upper = [1.0]
    at_risk = [n]

    # Greenwood's formula for variance
    var_sum = 0.0
    z = stats.norm.ppf(1 - (1 - confidence) / 2)

    n_at_risk = n
    current_survival = 1.0

    for t in event_times:
        # Count events and censored at this time
        d_i = sum(1 for dur, evt in data if dur == t and evt)  # events at t
        c_i = sum(1 for dur, evt in data if dur == t and not evt)  # censored at t

        # Count departures before this time (reduce n_at_risk)
        while data and data[0][0] < t:
            dur, evt = data.pop(0)
            n_at_risk -= 1

        if n_at_risk <= 0:
            break

        # Kaplan-Meier product-limit formula
        survival_step = 1 - d_i / n_at_risk
        current_survival *= survival_step

        # Greenwood's formula for variance
        if n_at_risk > d_i:
            var_sum += d_i / (n_at_risk * (n_at_risk - d_i))

        # Confidence interval using log transformation (more stable)
        if current_survival > 0 and var_sum > 0:
            se = current_survival * math.sqrt(var_sum)
            # Log transformation for CI
            log_s = math.log(current_survival)
            se_log = se / current_survival if current_survival > 0 else 0
            ci_l = math.exp(log_s - z * se_log)
            ci_u = math.exp(log_s + z * se_log)
            ci_lower.append(max(0, min(1, ci_l)))
            ci_upper.append(max(0, min(1, ci_u)))
        else:
            ci_lower.append(current_survival)
            ci_upper.append(current_survival)

        times.append(t)
        survival.append(current_survival)
        at_risk.append(n_at_risk)

        # Remove events at this time from pool
        n_at_risk -= d_i + c_i

    # Find median survival (time when S(t) = 0.5)
    median = None
    for i, s in enumerate(survival):
        if s <= 0.5:
            median = times[i]
            break

    n_events = sum(1 for _, e in zip(durations, events) if e)
    n_censored = len(durations) - n_events

    return SurvivalResult(
        times=times,
        survival_prob=survival,
        confidence_lower=ci_lower,
        confidence_upper=ci_upper,
        median_survival=median,
        at_risk=at_risk,
        n_events=n_events,
        n_censored=n_censored,
    )


def log_rank_test(
    group_a: tuple[list[float], list[bool]],
    group_b: tuple[list[float], list[bool]],
) -> tuple[float, float]:
    """Compare survival curves between two groups using log-rank test.

    Args:
        group_a: Tuple of (durations, events) for first group
        group_b: Tuple of (durations, events) for second group

    Returns:
        Tuple of (chi-squared statistic, p-value)
    """
    durations_a, events_a = group_a
    durations_b, events_b = group_b

    # Combine all data
    all_data = []
    for d, e in zip(durations_a, events_a):
        all_data.append((d, e, "A"))
    for d, e in zip(durations_b, events_b):
        all_data.append((d, e, "B"))

    if not all_data:
        return 0.0, 1.0

    # Sort by time
    all_data.sort(key=lambda x: x[0])

    # Get unique event times
    event_times = sorted(set(d for d, e, g in all_data if e))

    if not event_times:
        return 0.0, 1.0

    # Track numbers at risk in each group
    n_a = len(durations_a)
    n_b = len(durations_b)

    # Log-rank test statistic components
    observed_a = 0
    expected_a = 0.0
    var_sum = 0.0

    # Process each event time
    idx = 0
    for t in event_times:
        # Count events and at-risk at this time
        d_a = sum(1 for d, e, g in all_data[idx:] if d == t and e and g == "A")
        d_b = sum(1 for d, e, g in all_data[idx:] if d == t and e and g == "B")
        d_total = d_a + d_b

        # Update at-risk counts (remove those with times < t)
        while idx < len(all_data) and all_data[idx][0] < t:
            if all_data[idx][2] == "A":
                n_a -= 1
            else:
                n_b -= 1
            idx += 1

        n_total = n_a + n_b
        if n_total <= 1:
            continue

        # Expected events in group A under null hypothesis
        e_a = d_total * n_a / n_total if n_total > 0 else 0

        observed_a += d_a
        expected_a += e_a

        # Variance component
        if n_total > 1:
            var_sum += (d_total * n_a * n_b * (n_total - d_total)) / (
                n_total * n_total * (n_total - 1)
            )

        # Remove events at this time
        for d, e, g in all_data[idx:]:
            if d == t:
                if g == "A":
                    n_a -= 1
                else:
                    n_b -= 1

    # Chi-squared statistic
    if var_sum <= 0:
        return 0.0, 1.0

    chi_sq = (observed_a - expected_a) ** 2 / var_sum
    p_value = 1 - stats.chi2.cdf(chi_sq, df=1)

    return float(chi_sq), float(p_value)


def competing_risks(
    durations: list[float],
    event_types: list[int],
) -> CompetingRisksResult:
    """Aalen-Johansen estimator for competing risks.

    For interconnection queues, models withdrawal vs completion as competing events.

    Args:
        durations: Time durations for each observation
        event_types: 0=censored (still active), 1=withdrew, 2=completed

    Returns:
        CompetingRisksResult with cumulative incidence functions
    """
    if len(durations) != len(event_types):
        raise ValueError("durations and event_types must have same length")

    if not durations:
        return CompetingRisksResult(
            times=[],
            cumulative_incidence={},
            event_counts={},
        )

    # Sort by duration
    data = sorted(zip(durations, event_types), key=lambda x: x[0])
    n = len(data)

    # Get unique times (all, not just events)
    all_times = sorted(set(d for d, _ in data))

    # Event types present (excluding 0 = censored)
    event_type_set = sorted(set(e for _, e in data if e > 0))

    if not event_type_set:
        return CompetingRisksResult(
            times=[0.0],
            cumulative_incidence={},
            event_counts={0: n},
        )

    # Initialize cumulative incidence for each event type
    cif: dict[int, list[float]] = {et: [0.0] for et in event_type_set}
    times = [0.0]

    # Kaplan-Meier for overall survival
    survival = 1.0
    n_at_risk = n

    for t in all_times:
        # Count events by type at this time
        events_at_t = {et: 0 for et in event_type_set}
        censored_at_t = 0

        for dur, et in data:
            if dur == t:
                if et == 0:
                    censored_at_t += 1
                else:
                    events_at_t[et] += 1

        total_events = sum(events_at_t.values())

        if n_at_risk <= 0:
            break

        # Update cumulative incidence for each event type
        for et in event_type_set:
            d_j = events_at_t[et]
            # Aalen-Johansen: CIF_j(t) = CIF_j(t-) + S(t-) * d_j / n
            cif[et].append(cif[et][-1] + survival * d_j / n_at_risk)

        times.append(t)

        # Update overall survival (all events are "deaths")
        survival *= 1 - total_events / n_at_risk

        # Update at-risk count
        n_at_risk -= total_events + censored_at_t

    # Count events by type
    event_counts = {et: sum(1 for _, e in data if e == et) for et in [0] + event_type_set}

    return CompetingRisksResult(
        times=times,
        cumulative_incidence=cif,
        event_counts=event_counts,
    )


def get_survival_data(
    db: Session,
    market: str | None = None,
    technology: str | None = None,
    min_mw: float | None = None,
    max_mw: float | None = None,
) -> tuple[list[float], list[bool], list[int]]:
    """Extract survival data from database.

    Returns:
        Tuple of (durations, events, event_types)
        - durations: days in queue
        - events: True if exited (withdrew/completed), False if still active
        - event_types: 0=censored, 1=withdrew, 2=completed
    """
    query = select(Project)

    if market:
        query = query.where(Project.market == market)
    if technology:
        query = query.where(Project.technology.ilike(f"%{technology}%"))
    if min_mw is not None:
        query = query.where(Project.power_mw >= min_mw)
    if max_mw is not None:
        query = query.where(Project.power_mw <= max_mw)

    projects = db.scalars(query).all()

    durations = []
    events = []
    event_types = []

    for p in projects:
        if not p.queue_snapshots:
            continue

        snapshot = p.queue_snapshots[-1]
        duration = float(snapshot.days_in_queue)

        if snapshot.status == "active":
            # Censored - still in queue
            durations.append(duration)
            events.append(False)
            event_types.append(0)
        elif snapshot.status == "withdrawn":
            # Event type 1: withdrew
            durations.append(duration)
            events.append(True)
            event_types.append(1)
        elif snapshot.status == "operational":
            # Event type 2: completed/operational
            durations.append(duration)
            events.append(True)
            event_types.append(2)
        # Skip suspended - treated as special case

    return durations, events, event_types


def hazard_rate(survival_result: SurvivalResult) -> list[dict[str, float]]:
    """Calculate time-varying hazard rates from survival curve.

    Returns list of dicts with time and hazard rate.
    """
    if len(survival_result.times) < 2:
        return []

    result = []
    for i in range(1, len(survival_result.times)):
        t_prev = survival_result.times[i - 1]
        t_curr = survival_result.times[i]
        s_prev = survival_result.survival_prob[i - 1]
        s_curr = survival_result.survival_prob[i]

        dt = t_curr - t_prev
        if dt > 0 and s_prev > 0:
            # Instantaneous hazard rate approximation
            h = -math.log(s_curr / s_prev) / dt if s_curr > 0 else float("inf")
            result.append({
                "time": t_curr,
                "hazard_rate": h,
                "hazard_rate_annual": h * 365,  # Annualized
            })

    return result
