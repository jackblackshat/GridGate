"""Application services: serialization, demo seeding, ledger analytics, overview."""

from __future__ import annotations

import math
from datetime import date, datetime
from pathlib import Path
from typing import Any

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import AuditLog, Base, DevelopmentCost, Milestone, ModelRun, ModelVersion, Project, QueueSnapshot

# Path to bundled LBNL data file (in repo root, one level up from backend/)
LBNL_DATA_FILE = Path(__file__).parent.parent.parent / "LBNL_Ix_Queue_Data_File_thru2025.xlsx"
from .demo.synthetic import synthetic_projects
from .finance.assumptions import FinancialAssumptions
from .finance.engine import run_model
from .finance.timeline import add_months

# Default lifecycle. Users can skip or rename stages per project because market
# procedures differ; the order here is a default, not a rule.
DEFAULT_STAGES: list[tuple[str, str]] = [
    ("origination", "Origination"),
    ("site_control", "Site control"),
    ("interconnection_application", "Interconnection application"),
    ("feasibility_study", "Feasibility / initial studies"),
    ("system_impact_study", "System impact study"),
    ("facilities_study", "Facilities study"),
    ("interconnection_agreement", "Interconnection agreement"),
    ("permitting", "Permitting"),
    ("commercial_structuring", "Commercial structuring"),
    ("financing", "Financing"),
    ("notice_to_proceed", "Notice to Proceed"),
    ("construction", "Construction"),
    ("commissioning", "Commissioning"),
    ("commercial_operation", "Commercial Operation Date"),
    ("operating_asset", "Operating asset"),
]
STAGE_INDEX = {k: i for i, (k, _) in enumerate(DEFAULT_STAGES)}
STAGE_LABEL = dict(DEFAULT_STAGES) | {"withdrawn": "Withdrawn"}


def to_jsonable(obj: Any) -> Any:
    """Convert engine output (numpy, dates, NaN) to JSON-safe values."""
    if isinstance(obj, dict):
        return {k: to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [to_jsonable(v) for v in obj.tolist()]
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return None if math.isnan(f) or math.isinf(f) else f
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, (date, datetime)):
        return obj.isoformat()
    return obj


def audit(db: Session, entity: str, entity_id: int | None, action: str,
          project_id: int | None = None, detail: dict | None = None) -> None:
    db.add(AuditLog(entity=entity, entity_id=entity_id, project_id=project_id, action=action,
                    detail=to_jsonable(detail) if detail else None))


def diff_assumptions(old: dict, new: dict, prefix: str = "") -> list[dict]:
    changes = []
    for k in sorted(set(old) | set(new)):
        path = f"{prefix}{k}"
        o, n = old.get(k), new.get(k)
        if isinstance(o, dict) and isinstance(n, dict):
            changes += diff_assumptions(o, n, path + ".")
        elif o != n:
            changes.append({"field": path, "old": o, "new": n})
    return changes


def run_and_store(db: Session, mv: ModelVersion) -> ModelRun:
    a = FinancialAssumptions.model_validate(mv.assumptions)
    result = to_jsonable(run_model(a))
    run = ModelRun(model_version_id=mv.id, engine_version=result["metadata"]["engine_version"],
                   checks_passed=all(c["passed"] for c in result["checks"]),
                   summary=result["summary"], result=result)
    db.add(run)
    project = mv.project
    if result["summary"].get("cod_date") and project.stage not in ("withdrawn", "operating_asset"):
        project.expected_cod = date.fromisoformat(result["summary"]["cod_date"])
    db.flush()
    audit(db, "model_run", run.id, "run", project.id,
          {"model_version": mv.version, "checks_passed": run.checks_passed})
    return run


def latest_run(mv: ModelVersion | None) -> ModelRun | None:
    return mv.runs[-1] if mv and mv.runs else None


# ---------------- Development capital ledger ----------------

def capital_at_risk(project: Project) -> dict[str, Any]:
    """Ledger-based development capital position.

    Incurred costs are sunk. Committed costs are contractually owed. Planned
    costs are discretionary until committed. Refundable amounts are only those
    flagged refundable in the ledger.
    """
    def amt(c: DevelopmentCost) -> float:
        return c.actual_amount if c.status == "incurred" and c.actual_amount is not None else c.estimated_amount

    incurred = sum(amt(c) for c in project.costs if c.status == "incurred")
    committed = sum(amt(c) for c in project.costs if c.status == "committed")
    planned = sum(amt(c) for c in project.costs if c.status == "planned")
    refundable_paid = sum(amt(c) for c in project.costs if c.status == "incurred" and c.refundable)
    refundable_committed = sum(amt(c) for c in project.costs if c.status == "committed" and c.refundable)
    next_ms = next((m for m in sorted(project.milestones, key=lambda m: m.sequence)
                    if m.status == "pending"), None)
    next_ms_cost = sum(amt(c) for c in project.costs
                       if c.status != "incurred" and next_ms and c.milestone == next_ms.stage)
    return {
        "capital_deployed": incurred,
        "committed_not_yet_paid": committed,
        "planned_discretionary": planned,
        "total_development_budget": incurred + committed + planned,
        "remaining_development_spend": committed + planned,
        "potentially_recoverable": refundable_paid + refundable_committed,
        "irrecoverable_deployed": incurred - refundable_paid,
        "loss_if_withdrawn_today": incurred + committed - refundable_paid - refundable_committed,
        "next_milestone": STAGE_LABEL.get(next_ms.stage, next_ms.stage) if next_ms else None,
        "capital_to_next_milestone": next_ms_cost,
        "basis": "Development cost ledger. Loss if withdrawn = incurred + committed - refundable.",
    }


# ---------------- Demo data ----------------

def _demo_ledger(p: dict) -> list[dict]:
    dev = p["assumptions"]["development"]
    sunk, remaining, rec = dev["spend_to_date"], dev["remaining_spend"], dev["recoverable_deposits"]
    vd = date.fromisoformat(p["assumptions"]["schedule"]["valuation_date"])
    rows = []
    if sunk:
        split = [("interconnection", "Study and interconnection deposits", rec, True),
                 ("land", "Land option payments and title work", 0.25 * (sunk - rec), False),
                 ("interconnection", "Interconnection study fees", 0.35 * (sunk - rec), False),
                 ("engineering", "Preliminary engineering and geotech", 0.2 * (sunk - rec), False),
                 ("permitting", "Environmental and permitting consultants", 0.2 * (sunk - rec), False)]
        for cat, desc, a, refundable in split:
            if a > 0:
                rows.append(dict(category=cat, description=desc, estimated_amount=a, actual_amount=a,
                                 status="incurred", refundable=refundable, payment_date=add_months(vd, -3),
                                 milestone=None))
    if remaining:
        stage_idx = STAGE_INDEX.get(p["stage"], 0)
        nxt = DEFAULT_STAGES[min(stage_idx + 1, len(DEFAULT_STAGES) - 1)][0]
        rows.append(dict(category="interconnection", description="Next study / security posting",
                         estimated_amount=0.3 * remaining, status="committed", refundable=False,
                         payment_date=add_months(vd, 3), milestone=nxt))
        rows.append(dict(category="permitting", description="Permitting and legal through NTP",
                         estimated_amount=0.3 * remaining, status="planned", refundable=False,
                         payment_date=add_months(vd, 9), milestone="permitting"))
        rows.append(dict(category="engineering", description="Detailed engineering and IE review",
                         estimated_amount=0.25 * remaining, status="planned", refundable=False,
                         payment_date=add_months(vd, 12), milestone="financing"))
        rows.append(dict(category="other", description="Development management and contingency",
                         estimated_amount=0.15 * remaining, status="planned", refundable=False,
                         payment_date=add_months(vd, 6), milestone=None))
    for r in rows:
        r.update(currency="USD", source="SYNTHETIC DEMO DATA", confidence="illustrative")
    return rows


def default_milestones(stage: str) -> list[dict]:
    current = STAGE_INDEX.get(stage, -1)
    out = []
    for i, (key, _) in enumerate(DEFAULT_STAGES):
        if stage == "operating_asset":
            status = "complete"
        elif stage == "withdrawn":
            status = "complete" if i <= 4 else "skipped"
        else:
            status = "complete" if 0 <= i < current else "pending"
        out.append(dict(stage=key, sequence=i, status=status))
    return out


def load_demo(db: Session, valuation_date: date | None = None) -> int:
    count = 0
    for p in synthetic_projects(valuation_date):
        if db.scalar(select(Project).where(Project.code == p["code"])):
            continue
        proj = Project(code=p["code"], name=p["name"], developer=p["developer"], market=p["market"],
                       state=p["state"], county=p["county"], lat=p["lat"], lon=p["lon"],
                       queue_status=p["queue_status"], power_mw=p["power_mw"], energy_mwh=p["energy_mwh"],
                       stage=p["stage"], is_synthetic=True, data_label=p["data_label"], notes=p.get("notes"),
                       queue_id=f"SYNTHETIC-{p['code']}")
        db.add(proj)
        db.flush()
        for c in _demo_ledger(p):
            db.add(DevelopmentCost(project_id=proj.id, **c))
        for m in default_milestones(p["stage"]):
            db.add(Milestone(project_id=proj.id, **m))
        mv = ModelVersion(project_id=proj.id, version=1, label="Base case (synthetic demo)",
                          change_note="Generated by demo loader", assumptions=p["assumptions"])
        db.add(mv)
        db.flush()
        db.refresh(proj)
        run_and_store(db, mv)
        audit(db, "project", proj.id, "create", proj.id, {"source": "demo loader"})
        count += 1
    db.commit()
    return count


def reset_demo(db: Session) -> int:
    for p in db.scalars(select(Project).where(Project.is_synthetic.is_(True))).all():
        db.delete(p)
    db.commit()
    return load_demo(db)


def create_all_for_tests(engine) -> None:
    Base.metadata.create_all(engine)


# ---------------- LBNL data import ----------------

def load_lbnl_data(db: Session, battery_only: bool = True, limit: int | None = 100) -> dict[str, Any]:
    """Load projects from bundled LBNL Queued Up 2025 data file.

    Args:
        db: Database session
        battery_only: If True, only load Battery Storage projects (default True)
        limit: Maximum projects to import (default 100, None for all)

    Returns:
        Dict with counts of loaded, skipped, and any errors
    """
    try:
        import openpyxl
    except ImportError:
        return {"error": "openpyxl not installed. Run: pip install openpyxl"}

    if not LBNL_DATA_FILE.exists():
        return {"error": f"LBNL data file not found at {LBNL_DATA_FILE}"}

    wb = openpyxl.load_workbook(LBNL_DATA_FILE, read_only=True, data_only=True)

    # Find the main data sheet
    sheet_name = "03. Complete Queue Data"
    if sheet_name not in wb.sheetnames:
        return {"error": f"Sheet '{sheet_name}' not found in workbook"}

    ws = wb[sheet_name]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return {"error": "No data found in sheet"}

    # Find the actual header row (first row with 'q_id' in first position)
    header_idx = 0
    for i, row in enumerate(rows):
        if row and str(row[0]).strip().lower() == "q_id":
            header_idx = i
            break

    headers = [str(h).strip().lower() if h else "" for h in rows[header_idx]]

    # Map LBNL columns to indices
    col_map = {}
    for i, h in enumerate(headers):
        col_map[h] = i

    loaded = 0
    skipped = 0
    errors = []

    for row_idx, row in enumerate(rows[header_idx + 1:], start=header_idx + 2):
        if limit and loaded >= limit:
            break

        def get(col: str) -> Any:
            idx = col_map.get(col)
            return row[idx] if idx is not None and idx < len(row) else None

        # Filter to battery storage if requested
        type_clean = get("type_clean") or ""
        if battery_only and "battery" not in str(type_clean).lower():
            continue

        # Skip withdrawn projects for cleaner demo
        q_status = get("q_status") or ""
        if str(q_status).lower() == "withdrawn":
            continue

        # Build project code from queue_id or generate one
        q_id = get("q_id") or ""
        project_name = get("project_name") or get("poi_name") or f"LBNL-{row_idx}"

        # Create unique code
        if q_id and q_id != "not assigned":
            code = f"LBNL-{q_id}".replace(" ", "-")[:40]
        else:
            code = f"LBNL-{row_idx}"

        # Skip if already exists
        if db.scalar(select(Project).where(Project.code == code)):
            skipped += 1
            continue

        # Get MW - use mw_1 for battery storage
        mw_1 = get("mw_1")
        try:
            power_mw = float(mw_1) if mw_1 else 0
        except (ValueError, TypeError):
            power_mw = 0

        if power_mw <= 0:
            skipped += 1
            continue

        # Estimate energy (default 4-hour duration for BESS)
        energy_mwh = power_mw * 4.0

        # Map queue status to stage
        q_status_lower = str(q_status).lower()
        ia_phase = str(get("ia_phase_clean") or "").lower()

        if "operational" in q_status_lower or "in-service" in ia_phase:
            stage = "operating_asset"
        elif "withdrawn" in q_status_lower:
            stage = "withdrawn"
        elif "ia" in ia_phase or "agreement" in ia_phase:
            stage = "interconnection_agreement"
        elif "facilities" in ia_phase:
            stage = "facilities_study"
        elif "system" in ia_phase:
            stage = "system_impact_study"
        elif "feasibility" in ia_phase:
            stage = "feasibility_study"
        else:
            stage = "interconnection_application"

        # Parse queue entry date for survival analysis
        q_date_raw = get("q_date")
        queue_entry_date = None
        if q_date_raw:
            try:
                if isinstance(q_date_raw, datetime):
                    queue_entry_date = q_date_raw.date()
                elif isinstance(q_date_raw, date):
                    queue_entry_date = q_date_raw
                else:
                    # Try parsing string date
                    from dateutil.parser import parse as parse_date
                    queue_entry_date = parse_date(str(q_date_raw)).date()
            except Exception:
                pass  # Keep as None if unparseable

        # Create the project
        try:
            proj = Project(
                code=code,
                name=str(project_name)[:200],
                developer=str(get("developer") or "")[:200] or None,
                market=str(get("region") or "")[:100] or None,
                state=str(get("state") or "")[:20] or None,
                county=str(get("county") or "")[:100] or None,
                point_of_interconnection=str(get("poi_name") or "")[:200] or None,
                queue_id=str(q_id)[:50] if q_id and q_id != "not assigned" else None,
                queue_status=str(q_status)[:50] or None,
                power_mw=power_mw,
                energy_mwh=energy_mwh,
                stage=stage,
                is_synthetic=False,
                data_label="LBNL Queued Up 2025 - real interconnection queue data",
                notes=f"Imported from LBNL data. Type: {type_clean}. Service: {get('service') or 'N/A'}"
            )
            db.add(proj)
            db.flush()

            # Create default milestones
            for m in default_milestones(stage):
                db.add(Milestone(project_id=proj.id, **m))

            # Create queue snapshot for survival analysis
            # Map LBNL status to our snapshot status
            snapshot_status = "active"
            if "operational" in q_status_lower or "in-service" in ia_phase:
                snapshot_status = "operational"
            elif "withdrawn" in q_status_lower:
                snapshot_status = "withdrawn"
            elif "suspended" in q_status_lower:
                snapshot_status = "suspended"

            # Calculate days in queue
            snapshot_date = date.today()
            days_in_queue = 0
            if queue_entry_date:
                days_in_queue = (snapshot_date - queue_entry_date).days

            db.add(QueueSnapshot(
                project_id=proj.id,
                snapshot_date=snapshot_date,
                queue_position=None,  # LBNL data doesn't provide position
                status=snapshot_status,
                days_in_queue=max(0, days_in_queue),
                capacity_mw=power_mw
            ))

            audit(db, "project", proj.id, "create", proj.id, {"source": "LBNL import"})
            loaded += 1

        except Exception as e:
            errors.append(f"Row {row_idx}: {e}")
            if len(errors) > 10:
                errors.append("... (truncated)")
                break

    db.commit()
    wb.close()

    return {
        "loaded": loaded,
        "skipped": skipped,
        "errors": errors if errors else None,
        "note": "LBNL Queued Up 2025 data. Projects imported without financial models - add assumptions via Project Underwriting.",
        "data_source": "Lawrence Berkeley National Laboratory - Queued Up 2026 Edition (CC BY 4.0)"
    }


def clear_lbnl_data(db: Session) -> int:
    """Remove all projects imported from LBNL data."""
    count = 0
    for p in db.scalars(select(Project).where(Project.data_label.contains("LBNL"))).all():
        db.delete(p)
        count += 1
    db.commit()
    return count


# ---------------- Portfolio overview ----------------

def project_row(p: Project) -> dict[str, Any]:
    mv = p.model_versions[-1] if p.model_versions else None
    run = latest_run(mv)
    s = run.summary if run else {}
    v = run.result.get("valuation", {}) if run else {}
    car = capital_at_risk(p)
    return {
        "id": p.id, "code": p.code, "name": p.name, "developer": p.developer, "market": p.market,
        "state": p.state, "county": p.county, "lat": p.lat, "lon": p.lon,
        "power_mw": p.power_mw, "energy_mwh": p.energy_mwh,
        "duration_hours": p.energy_mwh / p.power_mw, "stage": p.stage,
        "stage_label": STAGE_LABEL.get(p.stage, p.stage), "queue_status": p.queue_status,
        "expected_cod": p.expected_cod.isoformat() if p.expected_cod else None,
        "is_synthetic": p.is_synthetic, "data_label": p.data_label,
        "capital_deployed": car["capital_deployed"], "remaining_development_spend": car["remaining_development_spend"],
        "loss_if_withdrawn_today": car["loss_if_withdrawn_today"],
        "model_version": mv.version if mv else None, "model_version_id": mv.id if mv else None,
        "checks_passed": run.checks_passed if run else None,
        "senior_debt": s.get("senior_debt"), "min_annual_dscr": s.get("min_annual_dscr"),
        "llcr_at_cod": s.get("llcr_at_cod"), "project_irr": s.get("project_irr"),
        "project_npv": s.get("project_npv"), "equity_irr": s.get("equity_irr"),
        "equity_npv": s.get("equity_npv"), "probability_of_cod": v.get("probability_of_cod"),
        "risk_adjusted_npv": v.get("risk_adjusted_npv"),
    }


def overview(db: Session) -> dict[str, Any]:
    projects = db.scalars(select(Project).order_by(Project.code)).all()
    rows = [project_row(p) for p in projects]
    active = [r for r in rows if r["stage"] != "withdrawn"]
    by_stage: dict[str, dict[str, float]] = {}
    for r in rows:
        b = by_stage.setdefault(r["stage_label"], {"count": 0, "mw": 0.0})
        b["count"] += 1
        b["mw"] += r["power_mw"]
    last_run = db.scalar(select(func.max(ModelRun.run_at)))
    upcoming = []
    for p in projects:
        nxt = next((m for m in sorted(p.milestones, key=lambda m: m.sequence) if m.status == "pending"), None)
        if nxt and p.stage != "withdrawn":
            upcoming.append({"project_id": p.id, "code": p.code, "next_milestone": STAGE_LABEL[nxt.stage],
                             "planned_date": nxt.planned_date.isoformat() if nxt.planned_date else None})
    flags = []
    for r in active:
        reasons = []
        if r["probability_of_cod"] is not None and r["probability_of_cod"] < 0.3:
            reasons.append(f"probability of COD input {r['probability_of_cod']:.0%}")
        if r["risk_adjusted_npv"] is not None and r["risk_adjusted_npv"] < 0:
            reasons.append("negative risk-adjusted NPV")
        if r["checks_passed"] is False:
            reasons.append("model checks failing")
        if reasons:
            flags.append({"project_id": r["id"], "code": r["code"], "reasons": reasons})
    return {
        "total_projects": len(rows),
        "active_projects": len(active),
        "synthetic_projects": sum(r["is_synthetic"] for r in rows),
        "aggregate_mw": sum(r["power_mw"] for r in active),
        "aggregate_mwh": sum(r["energy_mwh"] for r in active),
        "capital_deployed": sum(r["capital_deployed"] for r in rows),
        "remaining_development_spend": sum(r["remaining_development_spend"] for r in active),
        "loss_if_all_withdrawn_today": sum(r["loss_if_withdrawn_today"] for r in active),
        "by_stage": by_stage,
        "upcoming_milestones": upcoming,
        "flagged_projects": flags,
        "latest_model_run": last_run.isoformat() if last_run else None,
        "basis": "Active projects exclude withdrawn. Capital figures from the development cost ledger.",
        "projects": rows,
    }
