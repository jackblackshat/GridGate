"""Data export endpoints for Excel/CSV integration."""

from __future__ import annotations

import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from gridgate.db import Project, ModelVersion, ModelRun, get_session

router = APIRouter(prefix="/api/export", tags=["export"])


@router.get("/projects.csv")
def export_projects_csv(
    db: Session = Depends(get_session),
    market: str | None = None,
    status: str | None = None,
) -> Response:
    """
    Export projects as CSV for Excel Power Query import.

    Usage in Excel:
    1. Data → Get Data → From Web
    2. Enter: http://localhost:8000/api/export/projects.csv
    3. Configure automatic refresh as needed
    """
    query = db.query(Project)

    if market:
        query = query.filter(Project.market == market)
    if status:
        query = query.filter(Project.queue_status == status)

    projects = query.all()

    output = io.StringIO()
    writer = csv.writer(output)

    # Header row
    writer.writerow([
        "id",
        "code",
        "name",
        "power_mw",
        "energy_mwh",
        "state",
        "county",
        "market",
        "queue_status",
        "technology",
        "stage",
        "expected_cod",
        "created_at",
    ])

    # Data rows
    for p in projects:
        writer.writerow([
            p.id,
            p.code,
            p.name,
            p.power_mw,
            p.energy_mwh,
            p.state or "",
            p.county or "",
            p.market or "",
            p.queue_status or "",
            p.technology or "",
            p.stage or "",
            p.expected_cod.isoformat() if p.expected_cod else "",
            p.created_at.isoformat() if p.created_at else "",
        ])

    csv_content = output.getvalue()

    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=gridgate_projects.csv"},
    )


@router.get("/assumptions.csv")
def export_assumptions_csv(db: Session = Depends(get_session)) -> Response:
    """Export all model versions with their assumptions as CSV."""
    versions = db.query(ModelVersion).all()

    output = io.StringIO()
    writer = csv.writer(output)

    # Collect all unique assumption keys
    all_keys: set[str] = set()
    for v in versions:
        if v.assumptions:
            all_keys.update(v.assumptions.keys())
    sorted_keys = sorted(all_keys)

    writer.writerow([
        "id",
        "project_id",
        "version",
        "label",
        "change_note",
        "created_at",
    ] + sorted_keys)

    for v in versions:
        row = [
            v.id,
            v.project_id,
            v.version,
            v.label,
            v.change_note or "",
            v.created_at.isoformat() if v.created_at else "",
        ]
        # Add assumption values in order
        for key in sorted_keys:
            row.append(v.assumptions.get(key, "") if v.assumptions else "")
        writer.writerow(row)

    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=gridgate_assumptions.csv"},
    )


@router.get("/model-runs.csv")
def export_model_runs_csv(
    db: Session = Depends(get_session),
    project_id: int | None = None,
) -> Response:
    """Export model run results as CSV."""
    query = db.query(ModelRun).join(ModelVersion)

    if project_id:
        query = query.filter(ModelVersion.project_id == project_id)

    runs = query.all()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "id",
        "model_version_id",
        "project_id",
        "version",
        "label",
        "engine_version",
        "checks_passed",
        "run_at",
        "irr",
        "npv",
        "total_revenue",
        "total_capex",
    ])

    for r in runs:
        summary = r.summary or {}
        writer.writerow([
            r.id,
            r.model_version_id,
            r.model_version.project_id,
            r.model_version.version,
            r.model_version.label,
            r.engine_version,
            r.checks_passed,
            r.run_at.isoformat() if r.run_at else "",
            summary.get("irr", ""),
            summary.get("npv", ""),
            summary.get("total_revenue", ""),
            summary.get("total_capex", ""),
        ])

    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=gridgate_model_runs.csv"},
    )


@router.get("/portfolio-summary.csv")
def export_portfolio_summary(db: Session = Depends(get_session)) -> Response:
    """
    Export portfolio summary with project details and latest model results.
    """
    projects = db.query(Project).all()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "project_id",
        "code",
        "project_name",
        "power_mw",
        "energy_mwh",
        "state",
        "market",
        "queue_status",
        "stage",
        "expected_cod",
        "latest_irr",
        "latest_npv",
    ])

    for project in projects:
        # Get latest model run if any
        latest_run = None
        if project.model_versions:
            for mv in reversed(project.model_versions):
                if mv.runs:
                    latest_run = mv.runs[-1]
                    break

        summary = latest_run.summary if latest_run else {}

        writer.writerow([
            project.id,
            project.code,
            project.name,
            project.power_mw,
            project.energy_mwh,
            project.state or "",
            project.market or "",
            project.queue_status or "",
            project.stage or "",
            project.expected_cod.isoformat() if project.expected_cod else "",
            summary.get("irr", ""),
            summary.get("npv", ""),
        ])

    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=gridgate_portfolio_summary.csv"},
    )


@router.get("/risk-analysis.csv")
def export_risk_analysis(db: Session = Depends(get_session)) -> Response:
    """
    Export risk analysis data for Excel modeling.

    Includes project risk scores and survival analysis metrics.
    """
    from gridgate.services.risk_model import project_risk_score

    projects = db.query(Project).all()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "project_id",
        "code",
        "project_name",
        "power_mw",
        "market",
        "queue_status",
        "stage",
        "days_in_stage",
        "risk_score",
        "risk_level",
        "completion_probability",
        "withdrawal_probability",
    ])

    today = date.today()

    for p in projects:
        risk = project_risk_score(p, db)
        days = 0
        if p.queue_snapshots:
            latest = max(p.queue_snapshots, key=lambda s: s.snapshot_date)
            days = latest.days_in_queue

        writer.writerow([
            p.id,
            p.code,
            p.name,
            p.power_mw,
            p.market or "",
            p.queue_status or "",
            p.stage or "",
            days,
            risk.get("score", ""),
            risk.get("level", ""),
            risk.get("completion_probability", ""),
            risk.get("withdrawal_probability", ""),
        ])

    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=gridgate_risk_analysis.csv"},
    )
