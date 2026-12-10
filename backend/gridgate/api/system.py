"""Health, portfolio overview/comparison, demo management and data-source catalogue."""

from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..db import Milestone, Project, get_session
from ..finance.engine import ENGINE_VERSION
from ..services import audit, clear_lbnl_data, default_milestones, load_demo, load_lbnl_data, LBNL_DATA_FILE, overview, project_row, reset_demo, STAGE_INDEX

router = APIRouter(prefix="/api", tags=["system"])

DATA_SOURCES: list[dict[str, Any]] = [
    {"name": "LBNL Queued Up (2026 edition)", "url": "https://emp.lbl.gov/queues/",
     "license": "CC BY 4.0 (attribution: Lawrence Berkeley National Laboratory and GridTracker)",
     "vintage": "Requests through 2025-12-31", "status": "in_use",
     "integration": "Bundled data file available. Import battery storage projects via Data Management."},
    {"name": "ERCOT market and interconnection reports", "url": "https://www.ercot.com/mktinfo/",
     "license": "Verify ERCOT terms before redistribution; not bundled", "vintage": "Per report",
     "status": "in_use", "integration": "Manual CSV/XLSX upload supported. Download reports from ERCOT and import."},
    {"name": "NLR 2025 Annual Technology Baseline - utility-scale battery storage",
     "url": "https://atb.nlr.gov/electricity/2025/utility-scale_battery_storage",
     "license": "Not stated on the page; source files not bundled", "vintage": "2025",
     "status": "in_use",
     "integration": "Methodology values (85% RTE, ~1 cycle/day, FOM 4% of capex incl. augmentation, "
                    "no VOM) referenced in assumption provenance. No ATB cost figures are bundled."},
    {"name": "GridGate synthetic demo dataset", "url": None, "license": "AGPL-3.0 (part of this repository)",
     "vintage": "Generated", "status": "available",
     "integration": "10 synthetic projects for testing. Load via Data Management if needed."},
    {"name": "User uploaded data", "url": None, "license": "User-provided",
     "vintage": "User-defined", "status": "in_use",
     "integration": "Upload your own CSV or Excel files with project data."},
]


@router.get("/health")
def health(db: Session = Depends(get_session)) -> dict[str, Any]:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "engine_version": ENGINE_VERSION, "database": db.get_bind().dialect.name}


@router.get("/overview")
def get_overview(db: Session = Depends(get_session)) -> dict[str, Any]:
    return overview(db)


@router.get("/portfolio/comparison.csv")
def comparison_csv(ids: str | None = None, db: Session = Depends(get_session)) -> StreamingResponse:
    q = select(Project).order_by(Project.code)
    if ids:
        q = q.where(Project.id.in_([int(i) for i in ids.split(",") if i.strip().isdigit()]))
    rows = [project_row(p) for p in db.scalars(q)]
    buf = io.StringIO()
    if rows:
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="project_comparison.csv"'})


@router.post("/demo/load")
def demo_load(db: Session = Depends(get_session)) -> dict[str, Any]:
    return {"loaded": load_demo(db), "note": "Synthetic demonstration data. Not real projects."}


@router.post("/demo/reset")
def demo_reset(db: Session = Depends(get_session)) -> dict[str, Any]:
    return {"reloaded": reset_demo(db), "note": "Synthetic projects deleted and regenerated; user projects kept."}


@router.post("/demo/clear")
def demo_clear(db: Session = Depends(get_session)) -> dict[str, Any]:
    """Clear all demo/synthetic projects without reloading."""
    count = 0
    for p in db.scalars(select(Project).where(Project.is_synthetic.is_(True))).all():
        db.delete(p)
        count += 1
    db.commit()
    return {"cleared": count, "note": "Synthetic projects removed. User data preserved."}


@router.get("/data/sources")
def data_sources() -> list[dict[str, Any]]:
    return DATA_SOURCES


# ---------------- LBNL data import ----------------

@router.get("/data/lbnl/status")
def lbnl_status() -> dict[str, Any]:
    """Check if bundled LBNL data file is available."""
    return {
        "available": LBNL_DATA_FILE.exists(),
        "path": str(LBNL_DATA_FILE) if LBNL_DATA_FILE.exists() else None,
        "source": "LBNL Queued Up 2026 Edition",
        "license": "CC BY 4.0 (attribution: Lawrence Berkeley National Laboratory and GridTracker)",
        "vintage": "Requests through 2025-12-31"
    }


@router.post("/data/lbnl/load")
def lbnl_load(
    battery_only: bool = True,
    limit: int = 100,
    db: Session = Depends(get_session)
) -> dict[str, Any]:
    """Load projects from bundled LBNL Queued Up 2025 data file.

    Args:
        battery_only: Only import Battery Storage projects (default True)
        limit: Maximum projects to import (default 100)
    """
    return load_lbnl_data(db, battery_only=battery_only, limit=limit)


@router.post("/data/lbnl/clear")
def lbnl_clear(db: Session = Depends(get_session)) -> dict[str, Any]:
    """Remove all projects imported from LBNL data."""
    count = clear_lbnl_data(db)
    return {"cleared": count, "note": "LBNL-imported projects removed. User-created projects kept."}


# ---------------- File upload import ----------------

@router.post("/data/upload")
async def upload_data(
    file: UploadFile = File(...),
    db: Session = Depends(get_session)
) -> dict[str, Any]:
    """Upload custom project data from CSV or Excel file.

    Expected columns (CSV or first sheet of Excel):
    - code or project_id (required): Unique project identifier
    - name or project_name (required): Project name
    - power_mw (required): Power capacity in MW
    - energy_mwh (optional): Energy capacity in MWh (defaults to 4h duration)
    - developer (optional)
    - state (optional)
    - county (optional)
    - market or region (optional)
    - queue_id (optional)
    - queue_status (optional)
    - stage (optional): Development stage
    """
    import tempfile
    from pathlib import Path

    # Save uploaded file
    suffix = Path(file.filename or "data").suffix.lower()
    if suffix not in (".csv", ".xlsx", ".xls"):
        return {"error": f"Unsupported file format: {suffix}. Use CSV or Excel."}

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        if suffix == ".csv":
            import csv as csv_module
            with open(tmp_path, newline='', encoding='utf-8-sig') as f:
                reader = csv_module.DictReader(f)
                rows = list(reader)
        else:
            try:
                import openpyxl
            except ImportError:
                return {"error": "openpyxl not installed for Excel support"}

            wb = openpyxl.load_workbook(tmp_path, read_only=True, data_only=True)
            ws = wb.active
            all_rows = list(ws.iter_rows(values_only=True))
            if not all_rows:
                return {"error": "Empty spreadsheet"}
            headers = [str(h).strip().lower() if h else f"col_{i}" for i, h in enumerate(all_rows[0])]
            rows = [dict(zip(headers, row)) for row in all_rows[1:]]
            wb.close()

        loaded = 0
        skipped = 0
        errors = []

        for idx, row in enumerate(rows, start=2):
            def get(keys: list[str]) -> str | None:
                for k in keys:
                    v = row.get(k) or row.get(k.lower()) or row.get(k.replace("_", " "))
                    if v is not None and str(v).strip():
                        return str(v).strip()
                return None

            # Get required fields
            code = get(["code", "project_id", "id", "project_code"])
            name = get(["name", "project_name", "project"])
            power_str = get(["power_mw", "mw", "capacity_mw", "power"])

            if not code:
                code = f"UPLOAD-{idx}"
            if not name:
                errors.append(f"Row {idx}: Missing project name")
                continue

            try:
                power_mw = float(power_str) if power_str else 0
            except ValueError:
                errors.append(f"Row {idx}: Invalid power_mw value: {power_str}")
                continue

            if power_mw <= 0:
                errors.append(f"Row {idx}: power_mw must be positive")
                continue

            # Check for duplicates
            code = str(code)[:40]
            if db.scalar(select(Project).where(Project.code == code)):
                skipped += 1
                continue

            # Get optional fields
            energy_str = get(["energy_mwh", "mwh", "energy", "capacity_mwh"])
            try:
                energy_mwh = float(energy_str) if energy_str else power_mw * 4.0
            except ValueError:
                energy_mwh = power_mw * 4.0

            stage = get(["stage", "development_stage", "status"]) or "origination"
            if stage not in STAGE_INDEX and stage != "withdrawn":
                stage = "origination"

            proj = Project(
                code=code,
                name=str(name)[:200],
                developer=get(["developer", "dev"])[:200] if get(["developer", "dev"]) else None,
                market=get(["market", "region", "iso"])[:100] if get(["market", "region", "iso"]) else None,
                state=get(["state"])[:20] if get(["state"]) else None,
                county=get(["county"])[:100] if get(["county"]) else None,
                queue_id=get(["queue_id", "q_id"])[:50] if get(["queue_id", "q_id"]) else None,
                queue_status=get(["queue_status", "q_status"])[:50] if get(["queue_status", "q_status"]) else None,
                power_mw=power_mw,
                energy_mwh=energy_mwh,
                stage=stage,
                is_synthetic=False,
                data_label=f"User upload: {file.filename}"
            )
            db.add(proj)
            db.flush()

            # Create default milestones
            for m in default_milestones(stage):
                db.add(Milestone(project_id=proj.id, **m))

            audit(db, "project", proj.id, "create", proj.id, {"source": f"file upload: {file.filename}"})
            loaded += 1

            if len(errors) > 20:
                errors.append("... (truncated)")
                break

        db.commit()

        return {
            "loaded": loaded,
            "skipped": skipped,
            "errors": errors if errors else None,
            "filename": file.filename,
            "note": "Projects imported. Add financial assumptions via Project Underwriting."
        }

    finally:
        import os
        os.unlink(tmp_path)
