"""Geographic data API endpoints.

Flexible geographic aggregation that works with any user data:
- Groups by state, market, region, or custom field
- Returns data in a format suitable for choropleth maps or bar charts
- Handles international/non-US data gracefully
"""

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from gridgate.db import Project, get_session

router = APIRouter(prefix="/api/geo", tags=["geography"])


@router.get("/states")
def state_summary(db: Session = Depends(get_session)) -> list[dict]:
    """
    Aggregate queue metrics by state for choropleth map visualization.

    Returns:
        List of state summaries with project count, total MW, and avg queue time.
    """
    # Query projects grouped by state
    results = (
        db.query(
            Project.state,
            func.count(Project.id).label("project_count"),
            func.sum(Project.power_mw).label("total_mw"),
        )
        .filter(Project.state.isnot(None))
        .filter(Project.state != "")
        .group_by(Project.state)
        .all()
    )

    return [
        {
            "state": r.state,
            "project_count": r.project_count,
            "total_mw": float(r.total_mw) if r.total_mw else 0,
            "avg_days": None,  # Would need queue_snapshot data for accurate calculation
        }
        for r in results
    ]


@router.get("/projects")
def project_locations(
    db: Session = Depends(get_session),
    state: str | None = None,
    market: str | None = None,
    status: str | None = None,
    limit: int = 500,
) -> list[dict]:
    """
    Return project locations for map plotting and drill-down.

    Filter by state, market, or status to get projects in a specific region.
    """
    query = db.query(Project)

    if state:
        query = query.filter(Project.state == state)
    if market:
        query = query.filter(Project.market == market)
    if status:
        query = query.filter(Project.queue_status == status)

    projects = query.order_by(Project.power_mw.desc()).limit(limit).all()

    return [
        {
            "id": p.id,
            "code": p.code,
            "name": p.name,
            "power_mw": p.power_mw,
            "energy_mwh": p.energy_mwh,
            "state": p.state,
            "county": p.county,
            "market": p.market,
            "stage": p.stage,
            "queue_status": p.queue_status,
            "technology": p.technology,
            "expected_cod": p.expected_cod.isoformat() if p.expected_cod else None,
        }
        for p in projects
    ]


@router.get("/iso-regions")
def iso_region_summary(db: Session = Depends(get_session)) -> list[dict]:
    """
    Summary statistics by ISO/RTO region.
    """
    results = (
        db.query(
            Project.market,
            func.count(Project.id).label("project_count"),
            func.sum(Project.power_mw).label("total_mw"),
        )
        .filter(Project.market.isnot(None))
        .filter(Project.market != "")
        .group_by(Project.market)
        .all()
    )

    return [
        {
            "iso_market": r.market,
            "project_count": r.project_count,
            "total_mw": float(r.total_mw) if r.total_mw else 0,
            "avg_days": None,
        }
        for r in results
    ]


@router.get("/aggregate")
def aggregate_by_field(
    group_by: str = "state",
    db: Session = Depends(get_session),
) -> list[dict]:
    """
    Flexible geographic aggregation - group projects by any supported field.

    This endpoint adapts to whatever data users have imported:
    - state: US states or any region identifier
    - market: ISO/RTO, country, or any market identifier
    - county: County-level aggregation
    - technology: Group by technology type
    - stage: Group by development stage

    Returns consistent format for frontend visualization.
    """
    # Map allowed fields to Project columns
    field_map = {
        "state": Project.state,
        "market": Project.market,
        "county": Project.county,
        "technology": Project.technology,
        "stage": Project.stage,
        "developer": Project.developer,
    }

    if group_by not in field_map:
        return []

    column = field_map[group_by]

    results = (
        db.query(
            column.label("region"),
            func.count(Project.id).label("project_count"),
            func.sum(Project.power_mw).label("total_mw"),
            func.sum(Project.energy_mwh).label("total_mwh"),
        )
        .filter(column.isnot(None))
        .filter(column != "")
        .group_by(column)
        .order_by(func.sum(Project.power_mw).desc())
        .all()
    )

    return [
        {
            "region": r.region,
            "group_by": group_by,
            "project_count": r.project_count,
            "total_mw": float(r.total_mw) if r.total_mw else 0,
            "total_mwh": float(r.total_mwh) if r.total_mwh else 0,
        }
        for r in results
    ]


@router.get("/fields")
def available_fields(db: Session = Depends(get_session)) -> dict:
    """
    Return which geographic fields have data for the current dataset.

    Helps the frontend decide which grouping options to show.
    """
    state_count = db.query(func.count(Project.id)).filter(
        Project.state.isnot(None), Project.state != ""
    ).scalar() or 0

    market_count = db.query(func.count(Project.id)).filter(
        Project.market.isnot(None), Project.market != ""
    ).scalar() or 0

    county_count = db.query(func.count(Project.id)).filter(
        Project.county.isnot(None), Project.county != ""
    ).scalar() or 0

    return {
        "state": {"available": state_count > 0, "count": state_count},
        "market": {"available": market_count > 0, "count": market_count},
        "county": {"available": county_count > 0, "count": county_count},
        "total_projects": db.query(func.count(Project.id)).scalar() or 0,
    }
