"""WeasyPrint wrapper for PDF generation.

Renders Jinja2 HTML templates to PDF using WeasyPrint, with support for
fonts, page numbering, and draft watermarks.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader
from weasyprint import CSS, HTML

TEMPLATES_DIR = Path(__file__).parent / "templates"


def get_template_env() -> Environment:
    """Create Jinja2 environment with template directory."""
    env = Environment(
        loader=FileSystemLoader(TEMPLATES_DIR),
        autoescape=True,
    )
    # Add global filter for safe attribute access
    env.filters['get'] = lambda obj, key, default=None: obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)
    return env


def render_html(template_name: str, context: dict[str, Any]) -> str:
    """Render a Jinja2 template to HTML string.

    Args:
        template_name: Path to template relative to templates dir
        context: Template context variables

    Returns:
        Rendered HTML string
    """
    env = get_template_env()
    template = env.get_template(template_name)
    return template.render(**context)


def render_pdf(
    template_name: str,
    context: dict[str, Any],
    base_url: str | None = None,
) -> bytes:
    """Render HTML template to PDF bytes.

    Args:
        template_name: Path to template relative to templates dir
        context: Template context variables
        base_url: Base URL for resolving relative URLs

    Returns:
        PDF document as bytes
    """
    html_content = render_html(template_name, context)

    # Create HTML document
    html_doc = HTML(
        string=html_content,
        base_url=base_url or str(TEMPLATES_DIR),
    )

    # Render to PDF
    pdf_buffer = io.BytesIO()
    html_doc.write_pdf(pdf_buffer)
    pdf_buffer.seek(0)

    return pdf_buffer.getvalue()


def render_investment_memo(
    document_data: dict[str, Any],
    config: dict[str, Any],
    charts: dict[str, str] | None = None,
) -> bytes:
    """Render Investment Memorandum PDF.

    Args:
        document_data: Aggregated document data
        config: Document configuration
        charts: Optional dict of chart names to base64 PNG strings

    Returns:
        PDF document as bytes
    """
    context = {
        **document_data,
        "config": config,
        "charts": charts or {},
        "title": f"Investment Memorandum - {document_data['project']['name']}",
        "sections": config.get("sections", []),
    }

    return render_pdf("memo/layout.html", context)


def render_ic_presentation(
    document_data: dict[str, Any],
    config: dict[str, Any],
    charts: dict[str, str] | None = None,
) -> bytes:
    """Render IC Presentation PDF.

    Args:
        document_data: Aggregated document data
        config: Document configuration
        charts: Optional dict of chart names to base64 PNG strings

    Returns:
        PDF document as bytes
    """
    context = {
        **document_data,
        "config": config,
        "charts": charts or {},
        "title": f"IC Presentation - {document_data['project']['name']}",
    }

    return render_pdf("presentation/layout.html", context)
