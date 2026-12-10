"""Project risk modeling and scoring.

Calculates composite risk scores based on historical patterns,
queue position, market factors, and project characteristics.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Project, QueueSnapshot, RiskFactor
from .survival import get_survival_data, kaplan_meier


@dataclass
class RiskScore:
    """Composite risk assessment for a project."""

    overall_score: float  # 0-100, higher = more risk
    probability_of_withdrawal: float  # 0-1
    probability_of_completion: float  # 0-1
    expected_delay_months: float
    risk_level: str  # low, medium, high, critical
    drivers: list[dict[str, Any]]  # Individual risk factors

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall_score": self.overall_score,
            "probability_of_withdrawal": self.probability_of_withdrawal,
            "probability_of_completion": self.probability_of_completion,
            "expected_delay_months": self.expected_delay_months,
            "risk_level": self.risk_level,
            "drivers": self.drivers,
        }


# Risk factor weights for scoring
RISK_WEIGHTS = {
    "queue_duration": 0.25,  # Time in queue increases risk
    "project_size": 0.15,  # Larger projects have higher withdrawal rates
    "market_congestion": 0.20,  # Queue depth in market
    "stage_progress": 0.15,  # Earlier stage = higher risk
    "historical_market_rate": 0.25,  # Historical withdrawal rate in market
}

# Stage progression (later = less risk)
STAGE_RISK_SCORES = {
    "origination": 95,
    "site_control": 90,
    "interconnection_application": 85,
    "feasibility_study": 75,
    "system_impact_study": 65,
    "facilities_study": 55,
    "interconnection_agreement": 40,
    "permitting": 35,
    "commercial_structuring": 30,
    "financing": 25,
    "notice_to_proceed": 15,
    "construction": 10,
    "commissioning": 5,
    "commercial_operation": 2,
    "operating_asset": 0,
    "withdrawn": 100,
}


def calculate_withdrawal_rate(db: Session, market: str | None = None) -> float:
    """Calculate historical withdrawal rate for a market.

    Returns fraction of projects that withdrew (0-1).
    """
    query = select(Project)
    if market:
        query = query.where(Project.market == market)

    projects = db.scalars(query).all()
    if not projects:
        return 0.3  # Default assumption

    total = len(projects)
    withdrawn = sum(1 for p in projects if p.stage == "withdrawn")

    return withdrawn / total if total > 0 else 0.3


def calculate_market_congestion(db: Session, market: str) -> float:
    """Calculate market congestion score (0-100).

    Higher score = more congestion = higher risk.
    """
    # Count active projects in market
    active = db.scalar(
        select(Project)
        .where(Project.market == market)
        .where(Project.stage.notin_(["withdrawn", "operating_asset"]))
    )

    if not active:
        return 50  # Default middle score

    # Get total MW in queue
    projects = db.scalars(
        select(Project)
        .where(Project.market == market)
        .where(Project.stage.notin_(["withdrawn", "operating_asset"]))
    ).all()

    total_mw = sum(p.power_mw for p in projects)

    # Score based on MW in queue (thresholds based on typical market sizes)
    if total_mw < 5000:
        return 20
    elif total_mw < 20000:
        return 40
    elif total_mw < 50000:
        return 60
    elif total_mw < 100000:
        return 80
    else:
        return 95


def project_risk_score(project: Project, db: Session) -> RiskScore:
    """Calculate composite risk score for a project.

    Combines multiple factors:
    - Historical withdrawal rates for similar projects
    - Queue position/duration
    - Market-specific factors
    - Project size (larger = higher risk historically)
    """
    drivers = []

    # 1. Queue duration risk
    queue_days = 0
    if project.queue_snapshots:
        latest = max(project.queue_snapshots, key=lambda s: s.snapshot_date)
        queue_days = latest.days_in_queue

    # Score: 0-100 based on days (3 years = high risk)
    duration_score = min(100, queue_days / 1095 * 100)
    drivers.append({
        "factor": "Queue Duration",
        "score": round(duration_score, 1),
        "detail": f"{queue_days} days in queue",
        "weight": RISK_WEIGHTS["queue_duration"],
    })

    # 2. Project size risk
    # Larger projects historically have higher withdrawal rates
    mw = project.power_mw
    if mw < 50:
        size_score = 20
    elif mw < 100:
        size_score = 35
    elif mw < 200:
        size_score = 50
    elif mw < 500:
        size_score = 70
    else:
        size_score = 85

    drivers.append({
        "factor": "Project Size",
        "score": round(size_score, 1),
        "detail": f"{mw:.0f} MW capacity",
        "weight": RISK_WEIGHTS["project_size"],
    })

    # 3. Market congestion
    if project.market:
        congestion_score = calculate_market_congestion(db, project.market)
    else:
        congestion_score = 50

    drivers.append({
        "factor": "Market Congestion",
        "score": round(congestion_score, 1),
        "detail": f"Queue depth in {project.market or 'unknown market'}",
        "weight": RISK_WEIGHTS["market_congestion"],
    })

    # 4. Stage progress
    stage_score = STAGE_RISK_SCORES.get(project.stage, 50)
    drivers.append({
        "factor": "Development Stage",
        "score": round(stage_score, 1),
        "detail": f"Current stage: {project.stage}",
        "weight": RISK_WEIGHTS["stage_progress"],
    })

    # 5. Historical market withdrawal rate
    if project.market:
        market_withdrawal_rate = calculate_withdrawal_rate(db, project.market)
    else:
        market_withdrawal_rate = calculate_withdrawal_rate(db)

    historical_score = market_withdrawal_rate * 100
    drivers.append({
        "factor": "Historical Market Rate",
        "score": round(historical_score, 1),
        "detail": f"{market_withdrawal_rate:.1%} withdrawal rate in market",
        "weight": RISK_WEIGHTS["historical_market_rate"],
    })

    # Calculate weighted overall score
    overall_score = sum(
        d["score"] * d["weight"] for d in drivers
    )

    # Determine risk level
    if overall_score < 25:
        risk_level = "low"
    elif overall_score < 50:
        risk_level = "medium"
    elif overall_score < 75:
        risk_level = "high"
    else:
        risk_level = "critical"

    # Estimate probabilities
    prob_withdrawal = min(0.95, overall_score / 100 * 0.8)
    prob_completion = 1 - prob_withdrawal

    # Estimate expected delay (months)
    expected_delay = overall_score / 100 * 24  # Up to 24 months delay at max risk

    return RiskScore(
        overall_score=round(overall_score, 1),
        probability_of_withdrawal=round(prob_withdrawal, 3),
        probability_of_completion=round(prob_completion, 3),
        expected_delay_months=round(expected_delay, 1),
        risk_level=risk_level,
        drivers=drivers,
    )


def risk_drivers(project: Project, db: Session) -> list[dict[str, Any]]:
    """Get detailed breakdown of risk factors for a project."""
    score = project_risk_score(project, db)
    return score.drivers


def portfolio_risk_summary(project_ids: list[int], db: Session) -> dict[str, Any]:
    """Aggregate risk metrics across a portfolio of projects.

    Returns portfolio-level risk statistics.
    """
    projects = db.scalars(
        select(Project).where(Project.id.in_(project_ids))
    ).all()

    if not projects:
        return {
            "portfolio_size": 0,
            "total_mw": 0,
            "avg_risk_score": 0,
            "risk_distribution": {},
            "highest_risk_projects": [],
        }

    scores = []
    risk_distribution = {"low": 0, "medium": 0, "high": 0, "critical": 0}
    project_risks = []

    for p in projects:
        score = project_risk_score(p, db)
        scores.append(score.overall_score)
        risk_distribution[score.risk_level] += 1
        project_risks.append({
            "project_id": p.id,
            "code": p.code,
            "name": p.name,
            "risk_score": score.overall_score,
            "risk_level": score.risk_level,
            "power_mw": p.power_mw,
        })

    # Sort by risk score descending
    project_risks.sort(key=lambda x: -x["risk_score"])

    # Calculate portfolio metrics
    total_mw = sum(p.power_mw for p in projects)
    avg_score = sum(scores) / len(scores) if scores else 0

    # Weight-at-risk: MW weighted by withdrawal probability
    weighted_risk = sum(
        p["power_mw"] * (p["risk_score"] / 100)
        for p in project_risks
    )

    return {
        "portfolio_size": len(projects),
        "total_mw": round(total_mw, 1),
        "avg_risk_score": round(avg_score, 1),
        "mw_at_risk": round(weighted_risk, 1),
        "risk_distribution": risk_distribution,
        "highest_risk_projects": project_risks[:5],
        "lowest_risk_projects": project_risks[-5:] if len(project_risks) >= 5 else project_risks,
    }


def survival_by_market(db: Session) -> dict[str, dict[str, Any]]:
    """Calculate survival statistics by market.

    Returns survival curves for each market for comparison.
    """
    # Get all markets
    markets = db.scalars(
        select(Project.market)
        .where(Project.market.isnot(None))
        .distinct()
    ).all()

    result = {}
    for market in markets:
        if not market:
            continue

        durations, events, _ = get_survival_data(db, market=market)

        if not durations:
            continue

        survival = kaplan_meier(durations, events)

        result[market] = {
            "n_projects": len(durations),
            "n_events": survival.n_events,
            "median_survival_days": survival.median_survival,
            "median_survival_years": (
                survival.median_survival / 365 if survival.median_survival else None
            ),
            "survival_at_1_year": next(
                (s for t, s in zip(survival.times, survival.survival_prob) if t >= 365),
                survival.survival_prob[-1] if survival.survival_prob else None,
            ),
            "survival_at_3_years": next(
                (s for t, s in zip(survival.times, survival.survival_prob) if t >= 1095),
                survival.survival_prob[-1] if survival.survival_prob else None,
            ),
        }

    return result
