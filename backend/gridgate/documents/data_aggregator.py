"""Aggregate data from various sources for document generation.

Collects project info, model results, risk scores, scenarios, and Monte Carlo
results into a unified structure for rendering in templates.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.orm import Session

from ..db import ModelVersion, Project
from ..finance.assumptions import FinancialAssumptions
from ..finance.engine import run_model
from ..finance.sensitivities import DEFAULT_CASES, delay_sensitivity, run_cases, tornado
from ..services import capital_at_risk, latest_run, STAGE_LABEL, to_jsonable
from ..services.risk_model import project_risk_score


@dataclass
class DocumentData:
    """Unified data structure for document generation."""

    # Metadata
    generated_at: datetime
    document_type: str  # "investment_memo" or "ic_presentation"

    # Project information
    project: dict[str, Any]

    # Financial model data
    assumptions: dict[str, Any]
    model_version: dict[str, Any]
    model_result: dict[str, Any]

    # Computed metrics
    sources_uses: dict[str, Any]
    annual_dscr: list[dict[str, Any]]
    credit_metrics: dict[str, Any]

    # Risk and scenarios
    risk_score: dict[str, Any] | None = None
    scenarios: dict[str, Any] | None = None
    tornado_data: list[dict[str, Any]] = field(default_factory=list)
    delay_data: list[dict[str, Any]] = field(default_factory=list)

    # Capital at risk
    capital_at_risk: dict[str, Any] | None = None

    # Monte Carlo (if available)
    monte_carlo: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for template rendering."""
        return {
            "generated_at": self.generated_at.isoformat(),
            "document_type": self.document_type,
            "project": self.project,
            "assumptions": self.assumptions,
            "model_version": self.model_version,
            "model_result": self.model_result,
            "sources_uses": self.sources_uses,
            "annual_dscr": self.annual_dscr,
            "credit_metrics": self.credit_metrics,
            "risk_score": self.risk_score,
            "scenarios": self.scenarios,
            "tornado_data": self.tornado_data,
            "delay_data": self.delay_data,
            "capital_at_risk": self.capital_at_risk,
            "monte_carlo": self.monte_carlo,
        }


def _extract_project_info(project: Project) -> dict[str, Any]:
    """Extract project information for documents."""
    return {
        "id": project.id,
        "code": project.code,
        "name": project.name,
        "developer": project.developer,
        "owner": project.owner,
        "technology": project.technology,
        "chemistry": project.chemistry,
        "market": project.market,
        "state": project.state,
        "county": project.county,
        "lat": project.lat,
        "lon": project.lon,
        "point_of_interconnection": project.point_of_interconnection,
        "queue_id": project.queue_id,
        "queue_status": project.queue_status,
        "power_mw": project.power_mw,
        "energy_mwh": project.energy_mwh,
        "duration_hours": project.energy_mwh / project.power_mw if project.power_mw else 0,
        "stage": project.stage,
        "stage_label": STAGE_LABEL.get(project.stage, project.stage),
        "expected_cod": project.expected_cod.isoformat() if project.expected_cod else None,
        "is_synthetic": project.is_synthetic,
        "data_label": project.data_label,
        "notes": project.notes,
    }


def _extract_credit_metrics(result: dict[str, Any]) -> dict[str, Any]:
    """Extract credit metrics from model result."""
    summary = result.get("summary", {})
    return {
        "senior_debt": summary.get("senior_debt"),
        "total_uses": summary.get("total_uses"),
        "gearing": (
            summary.get("senior_debt", 0) / summary.get("total_uses", 1)
            if summary.get("total_uses")
            else None
        ),
        "binding_constraint": summary.get("binding_debt_constraint"),
        "debt_capacity_by_constraint": summary.get("debt_capacity_by_constraint", {}),
        "min_annual_dscr": summary.get("min_annual_dscr"),
        "avg_annual_dscr": summary.get("avg_annual_dscr"),
        "llcr_at_cod": summary.get("llcr_at_cod"),
        "plcr_at_cod": summary.get("plcr_at_cod"),
    }


def _extract_sources_uses(result: dict[str, Any]) -> dict[str, Any]:
    """Extract sources and uses from model result."""
    return {
        "sources": result.get("sources", {}),
        "uses": result.get("uses", {}),
        "total_sources": sum(result.get("sources", {}).values()),
        "total_uses": sum(result.get("uses", {}).values()),
    }


def aggregate_document_data(
    db: Session,
    model_version: ModelVersion,
    document_type: str = "investment_memo",
    include_risk: bool = True,
    include_scenarios: bool = True,
) -> DocumentData:
    """Aggregate all data needed for document generation.

    Args:
        db: Database session
        model_version: The ModelVersion to generate documents for
        document_type: Either "investment_memo" or "ic_presentation"
        include_risk: Whether to calculate risk scores
        include_scenarios: Whether to run scenario analysis

    Returns:
        DocumentData with all aggregated information
    """
    project = model_version.project

    # Get the latest run result or run the model
    run = latest_run(model_version)
    if run:
        result = run.result
    else:
        # Run the model if no stored result
        assumptions = FinancialAssumptions.model_validate(model_version.assumptions)
        result = to_jsonable(run_model(assumptions))

    # Get assumptions
    assumptions_dict = model_version.assumptions

    # Build model version info
    mv_info = {
        "id": model_version.id,
        "version": model_version.version,
        "label": model_version.label,
        "change_note": model_version.change_note,
        "created_at": model_version.created_at.isoformat(),
    }

    # Extract annual DSCR
    annual_dscr = result.get("annual_dscr", [])

    # Get risk score if requested
    risk_score = None
    if include_risk:
        try:
            rs = project_risk_score(project, db)
            risk_score = rs.to_dict()
        except Exception:
            pass  # Risk scoring may not be available

    # Get capital at risk
    car = capital_at_risk(project)

    # Run scenarios if requested
    scenarios = None
    tornado_data = []
    delay_data = []

    if include_scenarios:
        try:
            assumptions = FinancialAssumptions.model_validate(model_version.assumptions)
            cases_result = to_jsonable(run_cases(assumptions, DEFAULT_CASES))
            delay_result = to_jsonable(delay_sensitivity(assumptions))
            tornado_result = to_jsonable(tornado(assumptions, "equity_npv"))

            scenarios = {
                "cases": cases_result,
                "case_definitions": {k: v.model_dump() for k, v in DEFAULT_CASES.items()},
            }
            tornado_data = tornado_result
            delay_data = delay_result
        except Exception:
            pass  # Scenarios may fail for some assumptions

    return DocumentData(
        generated_at=datetime.now(UTC),
        document_type=document_type,
        project=_extract_project_info(project),
        assumptions=assumptions_dict,
        model_version=mv_info,
        model_result=result,
        sources_uses=_extract_sources_uses(result),
        annual_dscr=annual_dscr,
        credit_metrics=_extract_credit_metrics(result),
        risk_score=risk_score,
        scenarios=scenarios,
        tornado_data=tornado_data,
        delay_data=delay_data,
        capital_at_risk=car,
    )


def get_document_data_json(db: Session, model_version: ModelVersion) -> dict[str, Any]:
    """Get document data as JSON for preview endpoint."""
    data = aggregate_document_data(db, model_version)
    return data.to_dict()
