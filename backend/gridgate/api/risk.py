"""Risk Analysis API endpoints.

Provides survival curves, competing risks analysis, and project risk scoring.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Project, get_session
from ..services.risk_model import (
    portfolio_risk_summary,
    project_risk_score,
    risk_drivers,
    survival_by_market,
)
from ..services.survival import (
    competing_risks,
    get_survival_data,
    hazard_rate,
    kaplan_meier,
    log_rank_test,
)

router = APIRouter(prefix="/api/risk", tags=["risk"])


@router.get("/survival-curve")
def get_survival_curve(
    market: str | None = Query(None, description="Filter by ISO/RTO market"),
    technology: str | None = Query(None, description="Filter by technology"),
    min_mw: float | None = Query(None, description="Minimum capacity in MW"),
    max_mw: float | None = Query(None, description="Maximum capacity in MW"),
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Get Kaplan-Meier survival curve data.

    Returns survival probabilities over time with 95% confidence intervals.
    Projects are considered to have an "event" when they withdraw or complete.
    Active projects are right-censored.
    """
    durations, events, _ = get_survival_data(db, market, technology, min_mw, max_mw)

    if not durations:
        return {
            "error": "No data available for the specified filters",
            "filters": {
                "market": market,
                "technology": technology,
                "min_mw": min_mw,
                "max_mw": max_mw,
            },
        }

    result = kaplan_meier(durations, events)

    return {
        "survival_curve": result.to_dict(),
        "n_observations": len(durations),
        "filters": {
            "market": market,
            "technology": technology,
            "min_mw": min_mw,
            "max_mw": max_mw,
        },
        "interpretation": {
            "times": "Days in queue",
            "survival_prob": "Probability of still being active at time t",
            "median_survival": "Time at which 50% of projects have exited",
        },
    }


@router.get("/competing-risks")
def get_competing_risks(
    market: str | None = Query(None, description="Filter by ISO/RTO market"),
    technology: str | None = Query(None, description="Filter by technology"),
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Get competing risks analysis (withdrawal vs completion).

    Returns cumulative incidence functions showing probability of each
    outcome type over time.
    """
    durations, _, event_types = get_survival_data(db, market, technology)

    if not durations:
        return {
            "error": "No data available for the specified filters",
            "filters": {"market": market, "technology": technology},
        }

    result = competing_risks(durations, event_types)

    return {
        "competing_risks": result.to_dict(),
        "n_observations": len(durations),
        "event_types": {
            0: "Still active (censored)",
            1: "Withdrew",
            2: "Completed/Operational",
        },
        "filters": {"market": market, "technology": technology},
    }


@router.get("/project/{project_id}/score")
def get_project_risk_score(
    project_id: int,
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Get individual project risk assessment.

    Returns composite risk score with breakdown by factor.
    """
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    score = project_risk_score(project, db)

    return {
        "project_id": project_id,
        "project_code": project.code,
        "project_name": project.name,
        "risk_assessment": score.to_dict(),
    }


@router.get("/project/{project_id}/drivers")
def get_project_risk_drivers(
    project_id: int,
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Get detailed risk factor breakdown for a project.

    Returns individual risk factors with scores and weights.
    """
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    drivers = risk_drivers(project, db)

    return {
        "project_id": project_id,
        "project_code": project.code,
        "drivers": drivers,
    }


@router.get("/portfolio")
def get_portfolio_risk(
    ids: str = Query(..., description="Comma-separated project IDs"),
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Get portfolio-level risk summary.

    Aggregates risk metrics across multiple projects.
    """
    try:
        project_ids = [int(x.strip()) for x in ids.split(",") if x.strip()]
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project ID format")

    if not project_ids:
        raise HTTPException(status_code=400, detail="No project IDs provided")

    return portfolio_risk_summary(project_ids, db)


@router.get("/hazard-rates")
def get_hazard_rates(
    market: str | None = Query(None, description="Filter by ISO/RTO market"),
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Get time-varying failure (hazard) rates.

    Returns hazard rates showing how risk changes over time in queue.
    """
    durations, events, _ = get_survival_data(db, market)

    if not durations:
        return {
            "error": "No data available",
            "market": market,
        }

    survival = kaplan_meier(durations, events)
    rates = hazard_rate(survival)

    return {
        "hazard_rates": rates,
        "n_observations": len(durations),
        "market": market,
        "interpretation": "Annual hazard rate = probability of failure in next year given survival to time t",
    }


@router.get("/markets/comparison")
def get_markets_comparison(
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Compare survival statistics across markets.

    Returns side-by-side survival metrics for each ISO/RTO.
    """
    return {
        "markets": survival_by_market(db),
        "note": "Median survival is time at which 50% of projects have exited queue",
    }


@router.get("/compare-groups")
def compare_survival_groups(
    market_a: str = Query(..., description="First market to compare"),
    market_b: str = Query(..., description="Second market to compare"),
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Compare survival curves between two markets using log-rank test.

    Returns statistical test for significant differences.
    """
    durations_a, events_a, _ = get_survival_data(db, market=market_a)
    durations_b, events_b, _ = get_survival_data(db, market=market_b)

    if not durations_a or not durations_b:
        return {
            "error": "Insufficient data for comparison",
            "market_a": {"market": market_a, "n": len(durations_a)},
            "market_b": {"market": market_b, "n": len(durations_b)},
        }

    chi_sq, p_value = log_rank_test(
        (durations_a, events_a),
        (durations_b, events_b),
    )

    # Get individual survival curves
    survival_a = kaplan_meier(durations_a, events_a)
    survival_b = kaplan_meier(durations_b, events_b)

    return {
        "market_a": {
            "market": market_a,
            "n_observations": len(durations_a),
            "median_survival_days": survival_a.median_survival,
            "survival_curve": survival_a.to_dict(),
        },
        "market_b": {
            "market": market_b,
            "n_observations": len(durations_b),
            "median_survival_days": survival_b.median_survival,
            "survival_curve": survival_b.to_dict(),
        },
        "log_rank_test": {
            "chi_squared": round(chi_sq, 3),
            "p_value": round(p_value, 4),
            "significant_at_005": p_value < 0.05,
            "interpretation": (
                "Significant difference in survival curves"
                if p_value < 0.05
                else "No significant difference detected"
            ),
        },
    }
