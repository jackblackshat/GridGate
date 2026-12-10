"""API endpoints for document generation.

Provides endpoints for generating Investment Memorandums and IC Presentations
as PDF documents from saved model versions.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import ModelVersion, get_session
from ..documents.data_aggregator import get_document_data_json
from ..documents.generator import generate_ic_presentation, generate_investment_memo
from ..services import audit

router = APIRouter(prefix="/api", tags=["documents"])


class DocumentSection(StrEnum):
    """Available sections for Investment Memorandum."""

    EXECUTIVE_SUMMARY = "executive_summary"
    PROJECT_OVERVIEW = "project_overview"
    FINANCIAL_SUMMARY = "financial_summary"
    SOURCES_AND_USES = "sources_and_uses"
    CREDIT_METRICS = "credit_metrics"
    CASH_FLOW_PROJECTIONS = "cash_flow_projections"
    RISK_ASSESSMENT = "risk_assessment"
    SCENARIO_SENSITIVITY = "scenario_sensitivity"
    APPENDIX_ASSUMPTIONS = "appendix_assumptions"


class DocumentConfig(BaseModel):
    """Configuration for document generation."""

    sections: list[DocumentSection] = []  # Empty = all sections
    include_charts: bool = True
    draft_watermark: bool = False
    company_name: str = "GridGate"
    confidentiality_notice: str | None = None


def _get_model_version(db: Session, model_id: int) -> ModelVersion:
    """Get model version or raise 404."""
    mv = db.get(ModelVersion, model_id)
    if not mv:
        raise HTTPException(404, "Model version not found")
    return mv


@router.post("/documents/model-versions/{model_id}/investment-memo")
def create_investment_memo(
    model_id: int,
    config: DocumentConfig | None = None,
    db: Session = Depends(get_session),
) -> Response:
    """Generate Investment Memorandum PDF for a model version.

    Args:
        model_id: ID of the model version
        config: Optional document configuration
        db: Database session

    Returns:
        PDF file response
    """
    mv = _get_model_version(db, model_id)

    # Convert config to dict
    config_dict = config.model_dump() if config else {}
    config_dict["document_type"] = "investment_memo"

    # Generate PDF
    try:
        pdf_bytes = generate_investment_memo(db, mv, config_dict)
    except Exception as e:
        raise HTTPException(500, f"Failed to generate document: {e}") from e

    # Log the export
    audit(
        db,
        "model_version",
        mv.id,
        "export_investment_memo",
        mv.project_id,
        {"draft": config_dict.get("draft_watermark", False)},
    )
    db.commit()

    # Return PDF response
    filename = f"GridGate_{mv.project.code}_v{mv.version}_Investment_Memo.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/documents/model-versions/{model_id}/ic-presentation")
def create_ic_presentation(
    model_id: int,
    config: DocumentConfig | None = None,
    db: Session = Depends(get_session),
) -> Response:
    """Generate IC Presentation PPTX for a model version.

    Args:
        model_id: ID of the model version
        config: Optional document configuration
        db: Database session

    Returns:
        PPTX file response
    """
    mv = _get_model_version(db, model_id)

    # Convert config to dict
    config_dict = config.model_dump() if config else {}
    config_dict["document_type"] = "ic_presentation"

    # Generate PPTX
    try:
        pptx_bytes = generate_ic_presentation(db, mv, config_dict)
    except Exception as e:
        raise HTTPException(500, f"Failed to generate document: {e}") from e

    # Log the export
    audit(
        db,
        "model_version",
        mv.id,
        "export_ic_presentation",
        mv.project_id,
        {"draft": config_dict.get("draft_watermark", False)},
    )
    db.commit()

    # Return PPTX response
    filename = f"GridGate_{mv.project.code}_v{mv.version}_IC_Presentation.pptx"
    return Response(
        content=pptx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/documents/model-versions/{model_id}/document-data")
def get_document_data(
    model_id: int,
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Get document data as JSON for preview.

    This endpoint returns the aggregated data that would be used
    to generate documents, allowing frontend preview without
    generating the actual PDF.

    Args:
        model_id: ID of the model version
        db: Database session

    Returns:
        Document data as JSON
    """
    mv = _get_model_version(db, model_id)
    return get_document_data_json(db, mv)


@router.get("/documents/config-schema")
def get_config_schema() -> dict[str, Any]:
    """Get the configuration schema for document generation.

    Returns the JSON schema for DocumentConfig, including
    available sections and options.
    """
    return {
        "schema": DocumentConfig.model_json_schema(),
        "sections": [
            {
                "value": s.value,
                "label": s.value.replace("_", " ").title(),
            }
            for s in DocumentSection
        ],
        "defaults": {
            "sections": [],
            "include_charts": True,
            "draft_watermark": False,
            "company_name": "GridGate",
            "confidentiality_notice": None,
        },
    }
