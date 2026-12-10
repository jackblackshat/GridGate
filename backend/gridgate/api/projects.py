"""Project registry, development ledger and milestone endpoints."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import AuditLog, DevelopmentCost, Milestone, Project, get_session
from ..services import (
    DEFAULT_STAGES,
    STAGE_INDEX,
    STAGE_LABEL,
    audit,
    capital_at_risk,
    default_milestones,
    project_row,
)

router = APIRouter(prefix="/api", tags=["projects"])
VALID_STAGES = set(STAGE_INDEX) | {"withdrawn"}


class ProjectIn(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=200)
    developer: str | None = None
    owner: str | None = None
    chemistry: str | None = "LFP"
    market: str | None = None
    state: str | None = None
    county: str | None = None
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    point_of_interconnection: str | None = None
    queue_id: str | None = None
    queue_status: str | None = None
    power_mw: float = Field(gt=0)
    energy_mwh: float = Field(gt=0)
    stage: str = "origination"
    notes: str | None = None


class ProjectUpdate(BaseModel):
    name: str | None = None
    developer: str | None = None
    owner: str | None = None
    market: str | None = None
    state: str | None = None
    county: str | None = None
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    point_of_interconnection: str | None = None
    queue_id: str | None = None
    queue_status: str | None = None
    power_mw: float | None = Field(None, gt=0)
    energy_mwh: float | None = Field(None, gt=0)
    stage: str | None = None
    notes: str | None = None


class CostIn(BaseModel):
    category: str
    description: str
    estimated_amount: float = Field(ge=0)
    actual_amount: float | None = Field(None, ge=0)
    currency: str = "USD"
    payment_date: date | None = None
    milestone: str | None = None
    status: str = Field(pattern="^(incurred|committed|planned)$")
    refundable: bool = False
    source: str | None = None
    confidence: str | None = None


class MilestoneUpdate(BaseModel):
    status: str | None = Field(None, pattern="^(pending|complete|skipped)$")
    planned_date: date | None = None
    actual_date: date | None = None
    expected_cost: float | None = Field(None, ge=0)
    notes: str | None = None


def _get(db: Session, project_id: int) -> Project:
    p = db.get(Project, project_id)
    if not p:
        raise HTTPException(404, "Project not found")
    return p


def _check_stage(stage: str | None) -> None:
    if stage is not None and stage not in VALID_STAGES:
        raise HTTPException(422, f"Unknown stage '{stage}'. Valid: {sorted(VALID_STAGES)}")


@router.get("/stages")
def stages() -> list[dict[str, Any]]:
    return [{"key": k, "label": v, "sequence": i} for i, (k, v) in enumerate(DEFAULT_STAGES)]


@router.get("/projects")
def list_projects(db: Session = Depends(get_session)) -> list[dict[str, Any]]:
    return [project_row(p) for p in db.scalars(select(Project).order_by(Project.code))]


@router.post("/projects", status_code=201)
def create_project(body: ProjectIn, db: Session = Depends(get_session)) -> dict[str, Any]:
    _check_stage(body.stage)
    if db.scalar(select(Project).where(Project.code == body.code)):
        raise HTTPException(409, "A project with this code already exists")
    p = Project(**body.model_dump(), is_synthetic=False, data_label="User input")
    db.add(p)
    db.flush()
    for m in default_milestones(body.stage):
        db.add(Milestone(project_id=p.id, **m))
    audit(db, "project", p.id, "create", p.id, body.model_dump())
    db.commit()
    db.refresh(p)
    return project_row(p)


@router.get("/projects/{project_id}")
def get_project(project_id: int, db: Session = Depends(get_session)) -> dict[str, Any]:
    p = _get(db, project_id)
    row = project_row(p)
    row.update(
        owner=p.owner, chemistry=p.chemistry, point_of_interconnection=p.point_of_interconnection,
        queue_id=p.queue_id, notes=p.notes, created_at=p.created_at.isoformat(),
        updated_at=p.updated_at.isoformat(),
        capital_at_risk=capital_at_risk(p),
        model_versions=[{"id": m.id, "version": m.version, "label": m.label,
                         "created_at": m.created_at.isoformat(), "runs": len(m.runs)}
                        for m in p.model_versions],
    )
    return row


@router.put("/projects/{project_id}")
def update_project(project_id: int, body: ProjectUpdate, db: Session = Depends(get_session)) -> dict[str, Any]:
    p = _get(db, project_id)
    _check_stage(body.stage)
    changes = {}
    for k, v in body.model_dump(exclude_unset=True).items():
        if getattr(p, k) != v:
            changes[k] = {"old": getattr(p, k), "new": v}
            setattr(p, k, v)
    if changes:
        audit(db, "project", p.id, "update", p.id, changes)
    db.commit()
    return project_row(p)


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: int, db: Session = Depends(get_session)) -> None:
    p = _get(db, project_id)
    audit(db, "project", p.id, "delete", p.id, {"code": p.code, "name": p.name})
    db.delete(p)
    db.commit()


@router.get("/projects/{project_id}/costs")
def list_costs(project_id: int, db: Session = Depends(get_session)) -> list[dict[str, Any]]:
    p = _get(db, project_id)
    return [{c_.name: getattr(c, c_.name) for c_ in DevelopmentCost.__table__.columns} for c in p.costs]


@router.post("/projects/{project_id}/costs", status_code=201)
def add_cost(project_id: int, body: CostIn, db: Session = Depends(get_session)) -> dict[str, Any]:
    p = _get(db, project_id)
    if body.milestone:
        _check_stage(body.milestone)
    c = DevelopmentCost(project_id=p.id, **body.model_dump())
    db.add(c)
    db.flush()
    audit(db, "development_cost", c.id, "create", p.id, body.model_dump(mode="json"))
    db.commit()
    return {"id": c.id, **body.model_dump(mode="json")}


@router.delete("/projects/{project_id}/costs/{cost_id}", status_code=204)
def delete_cost(project_id: int, cost_id: int, db: Session = Depends(get_session)) -> None:
    c = db.get(DevelopmentCost, cost_id)
    if not c or c.project_id != project_id:
        raise HTTPException(404, "Cost not found")
    audit(db, "development_cost", c.id, "delete", project_id, {"description": c.description})
    db.delete(c)
    db.commit()


@router.get("/projects/{project_id}/capital-at-risk")
def get_capital_at_risk(project_id: int, db: Session = Depends(get_session)) -> dict[str, Any]:
    return capital_at_risk(_get(db, project_id))


@router.get("/projects/{project_id}/milestones")
def list_milestones(project_id: int, db: Session = Depends(get_session)) -> list[dict[str, Any]]:
    p = _get(db, project_id)
    return [{"id": m.id, "stage": m.stage, "label": STAGE_LABEL.get(m.stage, m.stage), "sequence": m.sequence,
             "status": m.status, "planned_date": m.planned_date, "actual_date": m.actual_date,
             "expected_cost": m.expected_cost, "notes": m.notes}
            for m in sorted(p.milestones, key=lambda m: m.sequence)]


@router.patch("/projects/{project_id}/milestones/{milestone_id}")
def update_milestone(project_id: int, milestone_id: int, body: MilestoneUpdate,
                     db: Session = Depends(get_session)) -> dict[str, Any]:
    m = db.get(Milestone, milestone_id)
    if not m or m.project_id != project_id:
        raise HTTPException(404, "Milestone not found")
    changes = body.model_dump(exclude_unset=True, mode="json")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(m, k, v)
    audit(db, "milestone", m.id, "update", project_id, changes)
    db.commit()
    return {"id": m.id, **changes}


@router.get("/audit-log")
def audit_log(project_id: int | None = None, limit: int = 200,
              db: Session = Depends(get_session)) -> list[dict[str, Any]]:
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 1000))
    if project_id is not None:
        q = q.where(AuditLog.project_id == project_id)
    return [{"id": a.id, "at": a.at.isoformat(), "entity": a.entity, "entity_id": a.entity_id,
             "project_id": a.project_id, "action": a.action, "detail": a.detail} for a in db.scalars(q)]
