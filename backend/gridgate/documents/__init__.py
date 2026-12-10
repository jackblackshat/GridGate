"""Document generation for Investment Memorandums and IC Presentations.

This module provides PDF generation capabilities for professional financial documents
using WeasyPrint with Jinja2 HTML templates.
"""

from .data_aggregator import DocumentData, aggregate_document_data
from .generator import generate_ic_presentation, generate_investment_memo
from .pdf_writer import render_pdf

__all__ = [
    "DocumentData",
    "aggregate_document_data",
    "generate_investment_memo",
    "generate_ic_presentation",
    "render_pdf",
]
