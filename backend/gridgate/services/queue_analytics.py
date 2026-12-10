"""Queue analytics service for Grid Intelligence.

Provides aggregated statistics, trends, and geographic breakdowns
of interconnection queue data from LBNL import.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, select, extract
from sqlalchemy.orm import Session

from ..db import Project, QueueSnapshot


def queue_summary(db: Session, filters: dict | None = None) -> dict[str, Any]:
    """Aggregate queue statistics with optional filtering.

    Args:
        db: Database session
        filters: Optional dict with keys:
            - market: Filter by ISO/RTO market
            - state: Filter by state
            - technology: Filter by technology type
            - min_mw: Minimum capacity filter
            - max_mw: Maximum capacity filter

    Returns:
        Dict with total projects, MW, average wait time, etc.
    """
    filters = filters or {}

    # Base query for active projects (not withdrawn or operational)
    query = select(Project).where(
        Project.stage.notin_(["withdrawn", "operating_asset"])
    )

    # Apply filters
    if filters.get("market"):
        query = query.where(Project.market == filters["market"])
    if filters.get("state"):
        query = query.where(Project.state == filters["state"])
    if filters.get("technology"):
        query = query.where(Project.technology.ilike(f"%{filters['technology']}%"))
    if filters.get("min_mw"):
        query = query.where(Project.power_mw >= filters["min_mw"])
    if filters.get("max_mw"):
        query = query.where(Project.power_mw <= filters["max_mw"])

    projects = db.scalars(query).all()

    if not projects:
        return {
            "total_projects": 0,
            "total_mw": 0.0,
            "total_mwh": 0.0,
            "avg_project_size_mw": 0.0,
            "avg_wait_days": 0,
            "median_wait_days": 0,
            "projects_by_stage": {},
            "filters_applied": filters,
        }

    # Calculate statistics
    total_mw = sum(p.power_mw for p in projects)
    total_mwh = sum(p.energy_mwh for p in projects)

    # Get wait times from queue snapshots
    wait_days = []
    for p in projects:
        if p.queue_snapshots:
            latest = max(p.queue_snapshots, key=lambda s: s.snapshot_date)
            wait_days.append(latest.days_in_queue)

    avg_wait = sum(wait_days) / len(wait_days) if wait_days else 0
    sorted_waits = sorted(wait_days)
    median_wait = sorted_waits[len(sorted_waits) // 2] if sorted_waits else 0

    # Group by stage
    by_stage: dict[str, dict[str, Any]] = defaultdict(lambda: {"count": 0, "mw": 0.0})
    for p in projects:
        by_stage[p.stage]["count"] += 1
        by_stage[p.stage]["mw"] += p.power_mw

    return {
        "total_projects": len(projects),
        "total_mw": round(total_mw, 1),
        "total_mwh": round(total_mwh, 1),
        "avg_project_size_mw": round(total_mw / len(projects), 1),
        "avg_wait_days": round(avg_wait),
        "median_wait_days": median_wait,
        "avg_wait_years": round(avg_wait / 365, 1),
        "projects_by_stage": dict(by_stage),
        "filters_applied": filters,
    }


def queue_trends(
    db: Session, market: str | None = None, months: int = 24
) -> list[dict[str, Any]]:
    """Monthly queue depth and flow metrics over time.

    Args:
        db: Database session
        market: Optional market filter
        months: Number of months of history (default 24)

    Returns:
        List of monthly data points with queue additions, withdrawals, completions
    """
    # Get all projects with LBNL data
    query = select(Project).where(Project.data_label.contains("LBNL"))
    if market:
        query = query.where(Project.market == market)

    projects = db.scalars(query).all()

    if not projects:
        return []

    # Get snapshots to analyze trends
    # For now, we'll aggregate by current state since we only have one snapshot per project
    # In a production system, we'd have periodic snapshots

    # Group projects by their queue entry date (approximated by snapshot)
    today = date.today()
    start_date = today - timedelta(days=months * 30)

    # Create monthly buckets
    monthly_data: dict[str, dict[str, Any]] = {}

    for i in range(months):
        month_date = today - timedelta(days=i * 30)
        month_key = month_date.strftime("%Y-%m")
        monthly_data[month_key] = {
            "month": month_key,
            "active_projects": 0,
            "active_mw": 0.0,
            "new_entries": 0,
            "new_mw": 0.0,
            "withdrawals": 0,
            "completions": 0,
        }

    # Analyze projects
    for p in projects:
        if p.queue_snapshots:
            snapshot = p.queue_snapshots[-1]
            # Estimate entry month based on days_in_queue
            if snapshot.days_in_queue > 0:
                entry_date = snapshot.snapshot_date - timedelta(days=snapshot.days_in_queue)
                entry_month = entry_date.strftime("%Y-%m")

                # Count as new entry in that month
                if entry_month in monthly_data:
                    monthly_data[entry_month]["new_entries"] += 1
                    monthly_data[entry_month]["new_mw"] += p.power_mw

            # Count current status
            if snapshot.status == "active":
                # Active in recent months
                for month_key in list(monthly_data.keys())[:6]:
                    monthly_data[month_key]["active_projects"] += 1
                    monthly_data[month_key]["active_mw"] += p.power_mw
            elif snapshot.status == "withdrawn":
                # Mark as withdrawal (in a real system we'd have the withdrawal date)
                pass
            elif snapshot.status == "operational":
                # Mark as completion
                pass

    # Convert to sorted list
    result = sorted(monthly_data.values(), key=lambda x: x["month"])
    return result


def regional_capacity(db: Session) -> list[dict[str, Any]]:
    """MW capacity by state/region for map visualization.

    Returns:
        List of dicts with state, market, project count, total MW
    """
    # Aggregate by state
    query = (
        select(
            Project.state,
            Project.market,
            func.count(Project.id).label("project_count"),
            func.sum(Project.power_mw).label("total_mw"),
            func.sum(Project.energy_mwh).label("total_mwh"),
        )
        .where(Project.stage.notin_(["withdrawn"]))
        .where(Project.state.isnot(None))
        .group_by(Project.state, Project.market)
        .order_by(func.sum(Project.power_mw).desc())
    )

    result = db.execute(query).all()

    return [
        {
            "state": row.state,
            "market": row.market,
            "project_count": row.project_count,
            "total_mw": round(row.total_mw, 1) if row.total_mw else 0,
            "total_mwh": round(row.total_mwh, 1) if row.total_mwh else 0,
        }
        for row in result
    ]


def technology_mix(db: Session, market: str | None = None) -> dict[str, Any]:
    """Battery vs solar vs wind breakdown by capacity.

    Args:
        db: Database session
        market: Optional market filter

    Returns:
        Dict with technology breakdown
    """
    query = select(Project).where(Project.stage.notin_(["withdrawn"]))
    if market:
        query = query.where(Project.market == market)

    projects = db.scalars(query).all()

    # Group by technology
    by_tech: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"count": 0, "mw": 0.0, "mwh": 0.0}
    )

    for p in projects:
        tech = p.technology or "Unknown"
        # Normalize technology names
        if "battery" in tech.lower() or "storage" in tech.lower():
            tech_key = "Battery Storage"
        elif "solar" in tech.lower() or "pv" in tech.lower():
            tech_key = "Solar"
        elif "wind" in tech.lower():
            tech_key = "Wind"
        elif "hybrid" in tech.lower():
            tech_key = "Hybrid"
        else:
            tech_key = tech

        by_tech[tech_key]["count"] += 1
        by_tech[tech_key]["mw"] += p.power_mw
        by_tech[tech_key]["mwh"] += p.energy_mwh

    total_mw = sum(t["mw"] for t in by_tech.values())

    # Calculate percentages and round values
    result = []
    for tech, data in sorted(by_tech.items(), key=lambda x: -x[1]["mw"]):
        result.append({
            "technology": tech,
            "count": data["count"],
            "mw": round(data["mw"], 1),
            "mwh": round(data["mwh"], 1),
            "pct_of_total": round(data["mw"] / total_mw * 100, 1) if total_mw > 0 else 0,
        })

    return {
        "total_mw": round(total_mw, 1),
        "total_projects": sum(t["count"] for t in by_tech.values()),
        "market": market,
        "technologies": result,
    }


def market_comparison(db: Session) -> list[dict[str, Any]]:
    """Side-by-side ISO/RTO metrics comparison.

    Returns:
        List of dicts with per-market statistics
    """
    # Get all markets
    markets_query = (
        select(Project.market)
        .where(Project.market.isnot(None))
        .where(Project.stage.notin_(["withdrawn"]))
        .distinct()
    )
    markets = [m for m in db.scalars(markets_query).all() if m]

    result = []
    for market in sorted(markets):
        # Get projects for this market
        projects = db.scalars(
            select(Project)
            .where(Project.market == market)
            .where(Project.stage.notin_(["withdrawn"]))
        ).all()

        if not projects:
            continue

        # Get queue wait times
        wait_days = []
        for p in projects:
            if p.queue_snapshots:
                latest = max(p.queue_snapshots, key=lambda s: s.snapshot_date)
                wait_days.append(latest.days_in_queue)

        avg_wait = sum(wait_days) / len(wait_days) if wait_days else 0

        # Count by stage
        active_count = sum(1 for p in projects if p.stage not in ["operating_asset"])
        operational_count = sum(1 for p in projects if p.stage == "operating_asset")

        # Calculate average project size
        total_mw = sum(p.power_mw for p in projects)
        avg_size = total_mw / len(projects) if projects else 0

        result.append({
            "market": market,
            "total_projects": len(projects),
            "active_projects": active_count,
            "operational_projects": operational_count,
            "total_mw": round(total_mw, 1),
            "avg_project_size_mw": round(avg_size, 1),
            "avg_wait_days": round(avg_wait),
            "avg_wait_years": round(avg_wait / 365, 1),
        })

    # Sort by total MW descending
    result.sort(key=lambda x: -x["total_mw"])

    return result
