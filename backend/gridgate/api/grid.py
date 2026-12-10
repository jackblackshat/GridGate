"""Grid Intelligence API endpoints.

Provides queue analytics, regional breakdowns, and market comparison data.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..db import get_session
from ..services.queue_analytics import (
    market_comparison,
    queue_summary,
    queue_trends,
    regional_capacity,
    technology_mix,
)

router = APIRouter(prefix="/api/grid", tags=["grid"])


@router.get("/summary")
def get_queue_summary(
    market: str | None = Query(None, description="Filter by ISO/RTO market"),
    state: str | None = Query(None, description="Filter by state"),
    technology: str | None = Query(None, description="Filter by technology type"),
    min_mw: float | None = Query(None, description="Minimum capacity in MW"),
    max_mw: float | None = Query(None, description="Maximum capacity in MW"),
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Get overall queue statistics with optional filters.

    Returns aggregated metrics including total projects, MW, average wait time.
    """
    filters = {}
    if market:
        filters["market"] = market
    if state:
        filters["state"] = state
    if technology:
        filters["technology"] = technology
    if min_mw is not None:
        filters["min_mw"] = min_mw
    if max_mw is not None:
        filters["max_mw"] = max_mw

    return queue_summary(db, filters)


@router.get("/trends")
def get_queue_trends(
    market: str | None = Query(None, description="Filter by ISO/RTO market"),
    months: int = Query(24, ge=1, le=60, description="Months of history"),
    db: Session = Depends(get_session),
) -> list[dict[str, Any]]:
    """Get time series of queue metrics.

    Returns monthly data points showing queue additions, withdrawals, and depth.
    """
    return queue_trends(db, market, months)


@router.get("/regional")
def get_regional_capacity(
    db: Session = Depends(get_session),
) -> list[dict[str, Any]]:
    """Get geographic breakdown of queue capacity.

    Returns MW by state/region for map visualization.
    """
    return regional_capacity(db)


@router.get("/technology-mix")
def get_technology_mix(
    market: str | None = Query(None, description="Filter by ISO/RTO market"),
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Get breakdown of capacity by technology type.

    Returns counts and MW for battery, solar, wind, hybrid, etc.
    """
    return technology_mix(db, market)


@router.get("/markets")
def get_market_comparison(
    db: Session = Depends(get_session),
) -> list[dict[str, Any]]:
    """Get side-by-side comparison of ISO/RTO markets.

    Returns per-market statistics for comparison.
    """
    return market_comparison(db)
