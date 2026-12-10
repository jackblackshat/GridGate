"""Main document generation orchestrator.

Coordinates data aggregation, chart generation, and PDF rendering
to produce complete Investment Memorandums and IC Presentations.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ..db import ModelVersion
from .chart_generator import generate_all_charts
from .data_aggregator import aggregate_document_data
from .pdf_writer import render_investment_memo
from .pptx_writer import render_ic_presentation


def generate_investment_memo(
    db: Session,
    model_version: ModelVersion,
    config: dict[str, Any] | None = None,
) -> bytes:
    """Generate Investment Memorandum PDF.

    Args:
        db: Database session
        model_version: ModelVersion to generate document for
        config: Optional document configuration

    Returns:
        PDF document as bytes
    """
    # Default configuration
    default_config = {
        "document_type": "investment_memo",
        "sections": [],  # Empty means all sections
        "include_charts": True,
        "draft_watermark": False,
        "company_name": "GridGate",
        "confidentiality_notice": None,
    }

    # Merge with provided config
    if config:
        default_config.update(config)

    # Aggregate data
    document_data = aggregate_document_data(
        db=db,
        model_version=model_version,
        document_type="investment_memo",
        include_risk=True,
        include_scenarios=True,
    )

    # Convert to dict for templates
    data_dict = document_data.to_dict()

    # Generate charts if enabled
    charts = {}
    if default_config["include_charts"]:
        charts = generate_all_charts(data_dict)

    # Render PDF
    return render_investment_memo(data_dict, default_config, charts)


def generate_ic_presentation(
    db: Session,
    model_version: ModelVersion,
    config: dict[str, Any] | None = None,
) -> bytes:
    """Generate IC Presentation PDF.

    Args:
        db: Database session
        model_version: ModelVersion to generate document for
        config: Optional document configuration

    Returns:
        PDF document as bytes
    """
    # Default configuration
    default_config = {
        "document_type": "ic_presentation",
        "include_charts": True,
        "draft_watermark": False,
        "company_name": "GridGate",
        "confidentiality_notice": None,
    }

    # Merge with provided config
    if config:
        default_config.update(config)

    # Aggregate data
    document_data = aggregate_document_data(
        db=db,
        model_version=model_version,
        document_type="ic_presentation",
        include_risk=True,
        include_scenarios=True,
    )

    # Convert to dict for templates
    data_dict = document_data.to_dict()

    # Generate charts if enabled
    charts = {}
    if default_config["include_charts"]:
        charts = generate_all_charts(data_dict)

    # Render PDF
    return render_ic_presentation(data_dict, default_config, charts)
