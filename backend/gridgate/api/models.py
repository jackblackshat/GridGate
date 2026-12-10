"""Financial model versions, runs, sensitivities and exports."""

from __future__ import annotations

import copy
import csv
import io
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from ..db import ModelVersion, Project, get_session
from ..exports.excel import build_workbook
from ..finance.assumptions import FinancialAssumptions
from ..finance.engine import ModelError, run_model
from ..finance.sensitivities import DEFAULT_CASES, ScenarioAdjustment, delay_sensitivity, run_cases, tornado
from ..services import audit, diff_assumptions, latest_run, run_and_store, to_jsonable

router = APIRouter(prefix="/api", tags=["financial models"])


class ModelVersionIn(BaseModel):
    label: str
    change_note: str | None = None
    assumptions: dict[str, Any]


class CasesIn(BaseModel):
    cases: dict[str, ScenarioAdjustment] | None = None


def _mv(db: Session, model_id: int) -> ModelVersion:
    mv = db.get(ModelVersion, model_id)
    if not mv:
        raise HTTPException(404, "Model version not found")
    return mv


def _assumptions(mv: ModelVersion) -> FinancialAssumptions:
    try:
        return FinancialAssumptions.model_validate(mv.assumptions)
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False)) from e


@router.get("/assumptions/schema")
def assumptions_schema() -> dict[str, Any]:
    return FinancialAssumptions.model_json_schema()


@router.get("/projects/{project_id}/assumptions-template")
def assumptions_template(project_id: int, db: Session = Depends(get_session)) -> dict[str, Any]:
    """Starting assumptions for a project without a model.

    Values are ILLUSTRATIVE placeholders the user must replace; ATB-derived
    methodology values carry NLR 2025 ATB provenance.
    """
    from datetime import date

    from ..demo.synthetic import _BASE
    from ..finance.assumptions import EvidenceClass, Provenance, atb_2025_benchmark_provenance

    p = db.get(Project, project_id)
    if not p:
        raise HTTPException(404, "Project not found")
    t = copy.deepcopy(_BASE)
    t["technical"].update(power_mw=p.power_mw, energy_mwh=p.energy_mwh)
    t["schedule"]["valuation_date"] = date.today().replace(day=1).isoformat()
    # Apply the ATB FOM methodology honestly: 4% of capital cost in $/kW per year.
    c = t["construction"]
    # Scale the illustrative 100 MW / 400 MWh template costs to this project's size.
    c["epc_price"] = round(c["epc_price"] * p.energy_mwh / 400.0)
    c["interconnection_upgrades"] = round(c["interconnection_upgrades"] * p.power_mw / 100.0)
    c["owner_costs"] = round(c["owner_costs"] * p.power_mw / 100.0)
    hard_cost = c["epc_price"] * (1 + c["contingency_pct_of_epc"]) + c["interconnection_upgrades"] + c["owner_costs"]
    t["opex"]["fixed_om_per_kw_year"] = round(0.04 * hard_cost / (p.power_mw * 1000), 2)
    t["opex"]["variable_om_per_mwh"] = 0.0
    prov = {k: v.model_dump() for k, v in atb_2025_benchmark_provenance().items()}
    for k in ("construction.epc_price", "revenue.merchant_revenue_per_kw_year", "revenue.toll_price_per_kw_month",
              "financing.interest_rate", "valuation.probability_of_cod", "development.remaining_spend"):
        prov[k] = Provenance(source="GridGate template", data_status=EvidenceClass.ILLUSTRATIVE_ASSUMPTION,
                             notes="Placeholder. Replace with project-specific evidence.").model_dump()
    t["provenance"] = prov
    return FinancialAssumptions.model_validate(t).model_dump(mode="json")


@router.get("/projects/{project_id}/model-versions")
def list_versions(project_id: int, db: Session = Depends(get_session)) -> list[dict[str, Any]]:
    p = db.get(Project, project_id)
    if not p:
        raise HTTPException(404, "Project not found")
    out = []
    for mv in p.model_versions:
        run = latest_run(mv)
        out.append({"id": mv.id, "version": mv.version, "label": mv.label, "change_note": mv.change_note,
                    "created_at": mv.created_at.isoformat(), "latest_run_at": run.run_at.isoformat() if run else None,
                    "checks_passed": run.checks_passed if run else None, "summary": run.summary if run else None})
    return out


@router.post("/projects/{project_id}/model-versions", status_code=201)
def create_version(project_id: int, body: ModelVersionIn, db: Session = Depends(get_session)) -> dict[str, Any]:
    """Create a new immutable model version, validate it and run it."""
    p = db.get(Project, project_id)
    if not p:
        raise HTTPException(404, "Project not found")
    try:
        a = FinancialAssumptions.model_validate(body.assumptions)
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False)) from e
    data = a.model_dump(mode="json")
    prev = p.model_versions[-1] if p.model_versions else None
    changes = diff_assumptions(prev.assumptions, data) if prev else []
    mv = ModelVersion(project_id=p.id, version=(prev.version + 1 if prev else 1), label=body.label,
                      change_note=body.change_note, assumptions=data)
    db.add(mv)
    db.flush()
    audit(db, "model_version", mv.id, "create", p.id,
          {"version": mv.version, "label": body.label, "changes": changes})
    try:
        run = run_and_store(db, mv)
    except ModelError as e:
        db.rollback()
        raise HTTPException(422, str(e)) from e
    db.commit()
    return {"id": mv.id, "version": mv.version, "changes": changes, "run_id": run.id,
            "checks_passed": run.checks_passed, "summary": run.summary}


class PreviewIn(BaseModel):
    assumptions: dict[str, Any]


@router.post("/model-versions/preview")
def preview(body: PreviewIn) -> dict[str, Any]:
    """Validate and run assumptions without saving (unsaved what-if)."""
    try:
        a = FinancialAssumptions.model_validate(body.assumptions)
        r = to_jsonable(run_model(a))
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False)) from e
    except ModelError as e:
        raise HTTPException(422, str(e)) from e
    r.pop("arrays")
    return r


@router.get("/model-versions/{model_id}")
def get_version(model_id: int, db: Session = Depends(get_session)) -> dict[str, Any]:
    mv = _mv(db, model_id)
    return {"id": mv.id, "project_id": mv.project_id, "version": mv.version, "label": mv.label,
            "change_note": mv.change_note, "assumptions": mv.assumptions, "created_at": mv.created_at.isoformat()}


@router.post("/model-versions/{model_id}/run")
def run_version(model_id: int, db: Session = Depends(get_session)) -> dict[str, Any]:
    mv = _mv(db, model_id)
    _assumptions(mv)
    run = run_and_store(db, mv)
    db.commit()
    return {"run_id": run.id, "checks_passed": run.checks_passed, "summary": run.summary}


@router.get("/model-versions/{model_id}/results")
def results(model_id: int, include_monthly: bool = True, db: Session = Depends(get_session)) -> dict[str, Any]:
    mv = _mv(db, model_id)
    run = latest_run(mv)
    if not run:
        raise HTTPException(404, "Model has not been run")
    res = dict(run.result)
    if not include_monthly:
        res.pop("arrays", None)
    res["run_id"] = run.id
    res["model_version"] = {"id": mv.id, "version": mv.version, "label": mv.label}
    res["project"] = {"id": mv.project.id, "name": mv.project.name, "is_synthetic": mv.project.is_synthetic,
                      "data_label": mv.project.data_label}
    return res


@router.post("/model-versions/{model_id}/what-if")
def what_if(model_id: int, adj: ScenarioAdjustment, db: Session = Depends(get_session)) -> dict[str, Any]:
    """Run an unsaved what-if on the server. Save it as a new version to keep it."""
    from ..finance.sensitivities import apply_adjustment
    a = apply_adjustment(_assumptions(_mv(db, model_id)), adj)
    r = to_jsonable(run_model(a))
    r.pop("arrays")
    return r


@router.post("/model-versions/{model_id}/scenarios")
def scenarios(model_id: int, body: CasesIn | None = None, db: Session = Depends(get_session)) -> dict[str, Any]:
    a = _assumptions(_mv(db, model_id))
    cases = (body.cases if body and body.cases else None) or DEFAULT_CASES
    return {
        "cases": to_jsonable(run_cases(a, cases)),
        "case_definitions": {k: v.model_dump() for k, v in cases.items()},
        "delay": to_jsonable(delay_sensitivity(a)),
        "tornado_equity_npv": to_jsonable(tornado(a, "equity_npv")),
        "note": "Case adjustments are illustrative defaults unless supplied by the user.",
    }


@router.get("/model-versions/{model_id}/export.xlsx")
def export_xlsx(model_id: int, db: Session = Depends(get_session)) -> Response:
    mv = _mv(db, model_id)
    a = _assumptions(mv)
    content = build_workbook(a, project={"name": mv.project.name, "code": mv.project.code,
                                         "is_synthetic": mv.project.is_synthetic,
                                         "data_label": mv.project.data_label},
                             model_version=mv.version, model_label=mv.label)
    fname = f"GridGate_{mv.project.code}_v{mv.version}.xlsx"
    audit(db, "model_version", mv.id, "export_xlsx", mv.project_id)
    db.commit()
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.get("/model-versions/{model_id}/monthly.csv")
def export_csv(model_id: int, db: Session = Depends(get_session)) -> StreamingResponse:
    run = latest_run(_mv(db, model_id))
    if not run:
        raise HTTPException(404, "Model has not been run")
    arr = run.result["arrays"]
    keys = list(arr.keys())
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(keys)
    for row in zip(*(arr[k] for k in keys), strict=True):
        w.writerow(row)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="model_{model_id}_monthly.csv"'})
