"""PowerPoint presentation generator using python-pptx.

Generates IC Presentation slides programmatically as PPTX files.
"""

from __future__ import annotations

import base64
import io
from typing import Any

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# Color scheme
COLORS = {
    "primary": RGBColor(0x1E, 0x3A, 0x5F),  # Dark blue
    "secondary": RGBColor(0x4A, 0x90, 0xA4),  # Teal
    "accent": RGBColor(0xF5, 0xA6, 0x23),  # Orange
    "positive": RGBColor(0x27, 0xAE, 0x60),  # Green
    "negative": RGBColor(0xE7, 0x4C, 0x3C),  # Red
    "text": RGBColor(0x1A, 0x1A, 0x1A),  # Dark gray
    "muted": RGBColor(0x66, 0x66, 0x66),  # Medium gray
    "white": RGBColor(0xFF, 0xFF, 0xFF),
}


def _add_title_slide(prs: Presentation, data: dict[str, Any], config: dict[str, Any]) -> None:
    """Add title slide."""
    slide_layout = prs.slide_layouts[6]  # Blank layout
    slide = prs.slides.add_slide(slide_layout)

    project = data["project"]

    # Company name
    company_box = slide.shapes.add_textbox(Inches(0.5), Inches(1), Inches(9), Inches(0.5))
    tf = company_box.text_frame
    p = tf.paragraphs[0]
    p.text = config.get("company_name", "GridGate").upper()
    p.font.size = Pt(14)
    p.font.bold = True
    p.font.color.rgb = COLORS["primary"]
    p.alignment = PP_ALIGN.CENTER

    # Main title
    title_box = slide.shapes.add_textbox(Inches(0.5), Inches(2.5), Inches(9), Inches(1))
    tf = title_box.text_frame
    p = tf.paragraphs[0]
    p.text = "Investment Committee Presentation"
    p.font.size = Pt(36)
    p.font.bold = True
    p.font.color.rgb = COLORS["primary"]
    p.alignment = PP_ALIGN.CENTER

    # Project name
    subtitle_box = slide.shapes.add_textbox(Inches(0.5), Inches(3.5), Inches(9), Inches(0.75))
    tf = subtitle_box.text_frame
    p = tf.paragraphs[0]
    p.text = project["name"]
    p.font.size = Pt(24)
    p.font.color.rgb = COLORS["secondary"]
    p.alignment = PP_ALIGN.CENTER

    # Project details
    details_box = slide.shapes.add_textbox(Inches(0.5), Inches(5), Inches(9), Inches(1.5))
    tf = details_box.text_frame
    tf.word_wrap = True

    p = tf.paragraphs[0]
    p.text = f"{project['power_mw']:.0f} MW / {project['energy_mwh']:.0f} MWh Battery Storage"
    p.font.size = Pt(14)
    p.font.color.rgb = COLORS["text"]
    p.alignment = PP_ALIGN.CENTER

    p = tf.add_paragraph()
    location = project.get("state", "")
    if project.get("market"):
        location += f" | {project['market']}"
    p.text = location
    p.font.size = Pt(12)
    p.font.color.rgb = COLORS["muted"]
    p.alignment = PP_ALIGN.CENTER

    p = tf.add_paragraph()
    p.text = data["generated_at"][:10]
    p.font.size = Pt(12)
    p.font.color.rgb = COLORS["muted"]
    p.alignment = PP_ALIGN.CENTER

    # Synthetic warning if applicable
    if project.get("is_synthetic"):
        warning_box = slide.shapes.add_textbox(Inches(1.5), Inches(6.5), Inches(7), Inches(0.5))
        tf = warning_box.text_frame
        p = tf.paragraphs[0]
        p.text = "Synthetic Data - Demonstration Only"
        p.font.size = Pt(11)
        p.font.bold = True
        p.font.color.rgb = COLORS["accent"]
        p.alignment = PP_ALIGN.CENTER


def _add_slide_header(slide, title: str, project_code: str, slide_num: int) -> None:
    """Add consistent header and footer to slide."""
    # Title
    title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.6))
    tf = title_box.text_frame
    p = tf.paragraphs[0]
    p.text = title
    p.font.size = Pt(28)
    p.font.bold = True
    p.font.color.rgb = COLORS["primary"]

    # Footer line
    footer_box = slide.shapes.add_textbox(Inches(0.5), Inches(7), Inches(9), Inches(0.3))
    tf = footer_box.text_frame
    p = tf.paragraphs[0]
    p.text = f"{project_code}  |  Confidential  |  Slide {slide_num}"
    p.font.size = Pt(9)
    p.font.color.rgb = COLORS["muted"]
    p.alignment = PP_ALIGN.CENTER


def _format_currency(value: float | None, decimals: int = 1) -> str:
    """Format value as currency in millions."""
    if value is None:
        return "N/A"
    return f"${value / 1_000_000:,.{decimals}f}m"


def _format_pct(value: float | None, decimals: int = 1) -> str:
    """Format value as percentage."""
    if value is None:
        return "N/A"
    return f"{value * 100:.{decimals}f}%"


def _format_multiple(value: float | None, decimals: int = 2) -> str:
    """Format value as multiple."""
    if value is None:
        return "N/A"
    return f"{value:.{decimals}f}x"


def _add_highlights_slide(prs: Presentation, data: dict[str, Any], slide_num: int) -> None:
    """Add Investment Highlights slide."""
    slide_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(slide_layout)

    project = data["project"]
    summary = data["model_result"]["summary"]
    assumptions = data["assumptions"]

    _add_slide_header(slide, "Investment Highlights", project["code"], slide_num)

    # Bullet points
    bullets_box = slide.shapes.add_textbox(Inches(0.5), Inches(1.2), Inches(9), Inches(3))
    tf = bullets_box.text_frame
    tf.word_wrap = True

    bullets = [
        f"{project['power_mw']:.0f} MW / {project['energy_mwh']:.0f} MWh battery storage project in {project.get('state', 'N/A')}",
        f"{assumptions['revenue']['contracted_share'] * 100:.0f}% contracted revenue under {assumptions['revenue']['contract_tenor_years']}-year tolling agreement",
        f"{_format_currency(summary['total_uses'])} total project cost with {summary['senior_debt'] / summary['total_uses'] * 100:.0f}% debt financing",
        f"{_format_pct(summary.get('equity_irr'))} equity IRR with {_format_currency(summary['equity_npv'])} NPV",
    ]

    for i, bullet in enumerate(bullets):
        if i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        p.text = f"• {bullet}"
        p.font.size = Pt(16)
        p.font.color.rgb = COLORS["text"]
        p.space_before = Pt(12)

    # Key metrics table
    metrics = [
        ("Equity IRR", _format_pct(summary.get("equity_irr"))),
        ("Project NPV", _format_currency(summary["project_npv"])),
        ("Senior Debt", _format_currency(summary["senior_debt"])),
        ("Min DSCR", _format_multiple(summary.get("min_annual_dscr"))),
    ]

    # Create metrics boxes
    start_x = 0.5
    box_width = 2.2
    for i, (label, value) in enumerate(metrics):
        x = start_x + i * (box_width + 0.1)
        box = slide.shapes.add_textbox(Inches(x), Inches(5), Inches(box_width), Inches(1.2))
        tf = box.text_frame
        tf.word_wrap = True

        p = tf.paragraphs[0]
        p.text = label
        p.font.size = Pt(10)
        p.font.color.rgb = COLORS["muted"]
        p.alignment = PP_ALIGN.CENTER

        p = tf.add_paragraph()
        p.text = value
        p.font.size = Pt(24)
        p.font.bold = True
        p.font.color.rgb = COLORS["primary"]
        p.alignment = PP_ALIGN.CENTER


def _add_project_slide(prs: Presentation, data: dict[str, Any], slide_num: int) -> None:
    """Add Project Summary slide."""
    slide_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(slide_layout)

    project = data["project"]
    assumptions = data["assumptions"]
    summary = data["model_result"]["summary"]

    _add_slide_header(slide, "Project Summary", project["code"], slide_num)

    # Left column - Project Details
    left_box = slide.shapes.add_textbox(Inches(0.5), Inches(1.2), Inches(4.5), Inches(5))
    tf = left_box.text_frame
    tf.word_wrap = True

    p = tf.paragraphs[0]
    p.text = "Project Details"
    p.font.size = Pt(14)
    p.font.bold = True
    p.font.color.rgb = COLORS["primary"]

    details = [
        ("Project Name", project["name"]),
        ("Developer", project.get("developer", "Not specified")),
        ("Technology", f"{project.get('technology', 'Battery')} ({project.get('chemistry', 'LFP')})"),
        ("Stage", project.get("stage_label", project.get("stage", "N/A"))),
        ("Power", f"{project['power_mw']:.1f} MW"),
        ("Energy", f"{project['energy_mwh']:.1f} MWh"),
        ("Duration", f"{project.get('duration_hours', project['energy_mwh'] / project['power_mw']):.1f} hours"),
    ]

    for label, value in details:
        p = tf.add_paragraph()
        p.text = f"{label}: {value}"
        p.font.size = Pt(11)
        p.font.color.rgb = COLORS["text"]
        p.space_before = Pt(6)

    # Right column - Location & Timeline
    right_box = slide.shapes.add_textbox(Inches(5.2), Inches(1.2), Inches(4.3), Inches(5))
    tf = right_box.text_frame
    tf.word_wrap = True

    p = tf.paragraphs[0]
    p.text = "Location & Timeline"
    p.font.size = Pt(14)
    p.font.bold = True
    p.font.color.rgb = COLORS["primary"]

    schedule = assumptions.get("schedule", {})
    timeline = [
        ("State", project.get("state", "Not specified")),
        ("Market/ISO", project.get("market", "Not specified")),
        ("POI", project.get("point_of_interconnection", "Not specified")[:30] + "..." if project.get("point_of_interconnection", "") and len(project.get("point_of_interconnection", "")) > 30 else project.get("point_of_interconnection", "Not specified")),
        ("Dev. Remaining", f"{schedule.get('development_months_remaining', 'N/A')} months"),
        ("Construction", f"{schedule.get('construction_months', 'N/A')} months"),
        ("Expected COD", summary.get("cod_date", "N/A")),
        ("Operating Life", f"{schedule.get('operating_life_years', 'N/A')} years"),
    ]

    for label, value in timeline:
        p = tf.add_paragraph()
        p.text = f"{label}: {value}"
        p.font.size = Pt(11)
        p.font.color.rgb = COLORS["text"]
        p.space_before = Pt(6)


def _add_financials_slide(prs: Presentation, data: dict[str, Any], slide_num: int) -> None:
    """Add Financial Overview slide."""
    slide_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(slide_layout)

    project = data["project"]
    summary = data["model_result"]["summary"]
    valuation = data["model_result"].get("valuation", {})
    financing = data["assumptions"].get("financing", {})

    _add_slide_header(slide, "Financial Overview", project["code"], slide_num)

    # Left column - Return Metrics
    left_box = slide.shapes.add_textbox(Inches(0.5), Inches(1.2), Inches(4.5), Inches(4.5))
    tf = left_box.text_frame
    tf.word_wrap = True

    p = tf.paragraphs[0]
    p.text = "Return Metrics"
    p.font.size = Pt(14)
    p.font.bold = True
    p.font.color.rgb = COLORS["primary"]

    returns = [
        ("Project IRR", _format_pct(summary.get("project_irr"))),
        ("Equity IRR", _format_pct(summary.get("equity_irr"))),
        ("Project NPV", _format_currency(summary["project_npv"])),
        ("Equity NPV", _format_currency(summary["equity_npv"])),
        ("Equity MOIC", _format_multiple(summary.get("equity_moic"))),
        ("Risk-Adj NPV", _format_currency(valuation.get("risk_adjusted_npv"))),
    ]

    for label, value in returns:
        p = tf.add_paragraph()
        p.text = f"{label}: {value}"
        p.font.size = Pt(12)
        p.font.color.rgb = COLORS["text"]
        p.space_before = Pt(8)

    # Right column - Financing Terms
    right_box = slide.shapes.add_textbox(Inches(5.2), Inches(1.2), Inches(4.3), Inches(4.5))
    tf = right_box.text_frame
    tf.word_wrap = True

    p = tf.paragraphs[0]
    p.text = "Financing Terms"
    p.font.size = Pt(14)
    p.font.bold = True
    p.font.color.rgb = COLORS["primary"]

    terms = [
        ("Total Project Cost", _format_currency(summary["total_uses"])),
        ("Senior Debt", _format_currency(summary["senior_debt"])),
        ("Equity Required", _format_currency(summary["total_uses"] - summary["senior_debt"])),
        ("Gearing", f"{summary['senior_debt'] / summary['total_uses'] * 100:.0f}%"),
        ("Interest Rate", _format_pct(financing.get("interest_rate"))),
        ("Debt Tenor", f"{financing.get('tenor_years', 'N/A')} years"),
    ]

    for label, value in terms:
        p = tf.add_paragraph()
        p.text = f"{label}: {value}"
        p.font.size = Pt(12)
        p.font.color.rgb = COLORS["text"]
        p.space_before = Pt(8)


def _add_sources_uses_slide(prs: Presentation, data: dict[str, Any], slide_num: int) -> None:
    """Add Sources & Uses slide."""
    slide_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(slide_layout)

    project = data["project"]
    sources_uses = data["sources_uses"]

    _add_slide_header(slide, "Sources & Uses", project["code"], slide_num)

    # Left column - Sources
    left_box = slide.shapes.add_textbox(Inches(0.5), Inches(1.2), Inches(4.5), Inches(4.5))
    tf = left_box.text_frame
    tf.word_wrap = True

    p = tf.paragraphs[0]
    p.text = "Sources of Capital"
    p.font.size = Pt(14)
    p.font.bold = True
    p.font.color.rgb = COLORS["primary"]

    total_sources = sources_uses.get("total_sources", 0)
    for source, amount in sources_uses.get("sources", {}).items():
        p = tf.add_paragraph()
        pct = amount / total_sources * 100 if total_sources else 0
        p.text = f"{source.replace('_', ' ').title()}: {_format_currency(amount)} ({pct:.0f}%)"
        p.font.size = Pt(11)
        p.font.color.rgb = COLORS["text"]
        p.space_before = Pt(6)

    p = tf.add_paragraph()
    p.text = f"Total: {_format_currency(total_sources)}"
    p.font.size = Pt(12)
    p.font.bold = True
    p.font.color.rgb = COLORS["primary"]
    p.space_before = Pt(12)

    # Right column - Uses
    right_box = slide.shapes.add_textbox(Inches(5.2), Inches(1.2), Inches(4.3), Inches(4.5))
    tf = right_box.text_frame
    tf.word_wrap = True

    p = tf.paragraphs[0]
    p.text = "Uses of Capital"
    p.font.size = Pt(14)
    p.font.bold = True
    p.font.color.rgb = COLORS["primary"]

    total_uses = sources_uses.get("total_uses", 0)
    for use, amount in sources_uses.get("uses", {}).items():
        p = tf.add_paragraph()
        pct = amount / total_uses * 100 if total_uses else 0
        p.text = f"{use.replace('_', ' ').title()}: {_format_currency(amount)} ({pct:.0f}%)"
        p.font.size = Pt(11)
        p.font.color.rgb = COLORS["text"]
        p.space_before = Pt(6)

    p = tf.add_paragraph()
    p.text = f"Total: {_format_currency(total_uses)}"
    p.font.size = Pt(12)
    p.font.bold = True
    p.font.color.rgb = COLORS["primary"]
    p.space_before = Pt(12)


def _add_credit_slide(prs: Presentation, data: dict[str, Any], slide_num: int) -> None:
    """Add Credit Analysis slide."""
    slide_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(slide_layout)

    project = data["project"]
    summary = data["model_result"]["summary"]
    financing = data["assumptions"].get("financing", {})

    _add_slide_header(slide, "Credit Analysis", project["code"], slide_num)

    # Key metrics
    metrics = [
        ("Min DSCR", _format_multiple(summary.get("min_annual_dscr")), f"Target: {financing.get('target_dscr', 'N/A')}x"),
        ("Avg DSCR", _format_multiple(summary.get("avg_annual_dscr")), ""),
        ("LLCR at COD", _format_multiple(summary.get("llcr_at_cod")), f"Min: {financing.get('min_llcr', 'N/A')}x"),
    ]

    start_x = 0.75
    box_width = 2.8
    for i, (label, value, note) in enumerate(metrics):
        x = start_x + i * (box_width + 0.2)
        box = slide.shapes.add_textbox(Inches(x), Inches(1.3), Inches(box_width), Inches(1.5))
        tf = box.text_frame
        tf.word_wrap = True

        p = tf.paragraphs[0]
        p.text = label
        p.font.size = Pt(11)
        p.font.color.rgb = COLORS["muted"]
        p.alignment = PP_ALIGN.CENTER

        p = tf.add_paragraph()
        p.text = value
        p.font.size = Pt(28)
        p.font.bold = True
        p.font.color.rgb = COLORS["primary"]
        p.alignment = PP_ALIGN.CENTER

        if note:
            p = tf.add_paragraph()
            p.text = note
            p.font.size = Pt(9)
            p.font.color.rgb = COLORS["muted"]
            p.alignment = PP_ALIGN.CENTER

    # Debt sizing constraints
    constraints_box = slide.shapes.add_textbox(Inches(0.5), Inches(3.5), Inches(9), Inches(3))
    tf = constraints_box.text_frame
    tf.word_wrap = True

    p = tf.paragraphs[0]
    p.text = "Debt Sizing Constraints"
    p.font.size = Pt(14)
    p.font.bold = True
    p.font.color.rgb = COLORS["primary"]

    binding = summary.get("binding_debt_constraint", "N/A")
    for constraint, capacity in summary.get("debt_capacity_by_constraint", {}).items():
        p = tf.add_paragraph()
        status = " (BINDING)" if constraint == binding else ""
        p.text = f"{constraint}: {_format_currency(capacity) if capacity else 'N/A'}{status}"
        p.font.size = Pt(11)
        p.font.color.rgb = COLORS["negative"] if constraint == binding else COLORS["text"]
        p.space_before = Pt(6)


def _add_risk_slide(prs: Presentation, data: dict[str, Any], slide_num: int) -> None:
    """Add Risk Assessment slide."""
    slide_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(slide_layout)

    project = data["project"]
    risk_score = data.get("risk_score")
    valuation = data["model_result"].get("valuation", {})
    capital_at_risk = data.get("capital_at_risk", {})

    _add_slide_header(slide, "Risk Assessment", project["code"], slide_num)

    if risk_score:
        # Risk score and level
        score_box = slide.shapes.add_textbox(Inches(0.5), Inches(1.3), Inches(4.5), Inches(2))
        tf = score_box.text_frame
        tf.word_wrap = True

        p = tf.paragraphs[0]
        p.text = f"Risk Score: {risk_score['overall_score']:.0f}/100"
        p.font.size = Pt(24)
        p.font.bold = True
        p.font.color.rgb = COLORS["primary"]

        p = tf.add_paragraph()
        p.text = f"Risk Level: {risk_score['risk_level'].upper()}"
        p.font.size = Pt(16)
        p.font.color.rgb = COLORS["negative"] if risk_score["risk_level"] in ["high", "critical"] else COLORS["accent"] if risk_score["risk_level"] == "medium" else COLORS["positive"]
        p.space_before = Pt(8)

        p = tf.add_paragraph()
        p.text = f"Probability of Completion: {risk_score['probability_of_completion'] * 100:.0f}%"
        p.font.size = Pt(12)
        p.font.color.rgb = COLORS["text"]
        p.space_before = Pt(8)

        # Risk drivers
        drivers_box = slide.shapes.add_textbox(Inches(5.2), Inches(1.3), Inches(4.3), Inches(4))
        tf = drivers_box.text_frame
        tf.word_wrap = True

        p = tf.paragraphs[0]
        p.text = "Risk Drivers"
        p.font.size = Pt(14)
        p.font.bold = True
        p.font.color.rgb = COLORS["primary"]

        for driver in risk_score.get("drivers", []):
            p = tf.add_paragraph()
            p.text = f"{driver['factor']}: {driver['score']:.0f}/100"
            p.font.size = Pt(11)
            p.font.color.rgb = COLORS["text"]
            p.space_before = Pt(6)
    else:
        # Basic risk info from valuation
        info_box = slide.shapes.add_textbox(Inches(0.5), Inches(1.3), Inches(9), Inches(4))
        tf = info_box.text_frame
        tf.word_wrap = True

        p = tf.paragraphs[0]
        p.text = "Development Risk Assessment"
        p.font.size = Pt(14)
        p.font.bold = True
        p.font.color.rgb = COLORS["primary"]

        items = [
            f"Probability of COD: {valuation.get('probability_of_cod', 0) * 100:.0f}%",
            f"Current Stage: {project.get('stage_label', project.get('stage', 'N/A'))}",
            f"Loss if Withdrawn: {_format_currency(capital_at_risk.get('loss_if_withdrawn_today', 0))}",
        ]

        for item in items:
            p = tf.add_paragraph()
            p.text = item
            p.font.size = Pt(12)
            p.font.color.rgb = COLORS["text"]
            p.space_before = Pt(8)


def _add_scenarios_slide(prs: Presentation, data: dict[str, Any], slide_num: int) -> None:
    """Add Scenario Analysis slide."""
    slide_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(slide_layout)

    project = data["project"]
    scenarios = data.get("scenarios")
    tornado_data = data.get("tornado_data", [])

    _add_slide_header(slide, "Scenario Analysis", project["code"], slide_num)

    if scenarios and scenarios.get("cases"):
        # Scenario table
        cases_box = slide.shapes.add_textbox(Inches(0.5), Inches(1.3), Inches(9), Inches(4.5))
        tf = cases_box.text_frame
        tf.word_wrap = True

        p = tf.paragraphs[0]
        p.text = "Key Scenarios"
        p.font.size = Pt(14)
        p.font.bold = True
        p.font.color.rgb = COLORS["primary"]

        # Header
        p = tf.add_paragraph()
        p.text = "Scenario                    Equity IRR    Equity NPV    Min DSCR"
        p.font.size = Pt(10)
        p.font.bold = True
        p.font.color.rgb = COLORS["muted"]
        p.space_before = Pt(12)

        for case in scenarios["cases"][:6]:
            p = tf.add_paragraph()
            name = case.get("case", "").replace("_", " ").title()[:20].ljust(20)
            irr = _format_pct(case.get("equity_irr")).rjust(12)
            npv = _format_currency(case.get("equity_npv")).rjust(14)
            dscr = _format_multiple(case.get("min_annual_dscr")).rjust(10)
            p.text = f"{name}{irr}{npv}{dscr}"
            p.font.size = Pt(10)
            p.font.color.rgb = COLORS["text"]
            p.space_before = Pt(4)

    elif tornado_data:
        # Sensitivity summary
        sens_box = slide.shapes.add_textbox(Inches(0.5), Inches(1.3), Inches(9), Inches(4.5))
        tf = sens_box.text_frame
        tf.word_wrap = True

        p = tf.paragraphs[0]
        p.text = "Key Sensitivities"
        p.font.size = Pt(14)
        p.font.bold = True
        p.font.color.rgb = COLORS["primary"]

        for item in tornado_data[:5]:
            p = tf.add_paragraph()
            var_name = item.get("variable", item.get("name", "Unknown"))
            low = _format_currency(item.get("low"))
            high = _format_currency(item.get("high"))
            p.text = f"{var_name}: {low} to {high}"
            p.font.size = Pt(11)
            p.font.color.rgb = COLORS["text"]
            p.space_before = Pt(8)
    else:
        no_data_box = slide.shapes.add_textbox(Inches(0.5), Inches(2.5), Inches(9), Inches(1))
        tf = no_data_box.text_frame
        p = tf.paragraphs[0]
        p.text = "Scenario analysis not available"
        p.font.size = Pt(14)
        p.font.color.rgb = COLORS["muted"]
        p.alignment = PP_ALIGN.CENTER


def _add_recommendation_slide(prs: Presentation, data: dict[str, Any], slide_num: int) -> None:
    """Add Recommendation slide."""
    slide_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(slide_layout)

    project = data["project"]
    summary = data["model_result"]["summary"]
    valuation = data["model_result"].get("valuation", {})
    assumptions = data["assumptions"]

    _add_slide_header(slide, "Recommendation", project["code"], slide_num)

    # Key metrics summary
    metrics_box = slide.shapes.add_textbox(Inches(0.5), Inches(1.3), Inches(9), Inches(1.5))
    tf = metrics_box.text_frame
    tf.word_wrap = True

    p = tf.paragraphs[0]
    p.text = "Investment Summary"
    p.font.size = Pt(14)
    p.font.bold = True
    p.font.color.rgb = COLORS["primary"]

    p = tf.add_paragraph()
    p.text = f"Equity IRR: {_format_pct(summary.get('equity_irr'))}  |  Risk-Adj NPV: {_format_currency(valuation.get('risk_adjusted_npv'))}  |  Equity Required: {_format_currency(summary['total_uses'] - summary['senior_debt'])}"
    p.font.size = Pt(12)
    p.font.color.rgb = COLORS["text"]
    p.space_before = Pt(8)

    # Strengths
    strengths_box = slide.shapes.add_textbox(Inches(0.5), Inches(3), Inches(4.4), Inches(3))
    tf = strengths_box.text_frame
    tf.word_wrap = True

    p = tf.paragraphs[0]
    p.text = "Strengths"
    p.font.size = Pt(12)
    p.font.bold = True
    p.font.color.rgb = COLORS["positive"]

    strengths = []
    if assumptions["revenue"]["contracted_share"] >= 0.5:
        strengths.append(f"{assumptions['revenue']['contracted_share'] * 100:.0f}% contracted revenue")
    if summary.get("min_annual_dscr") and summary["min_annual_dscr"] >= assumptions["financing"]["target_dscr"]:
        strengths.append(f"Strong DSCR ({summary['min_annual_dscr']:.2f}x)")
    if summary.get("equity_irr") and summary["equity_irr"] >= 0.12:
        strengths.append(f"Attractive returns ({summary['equity_irr'] * 100:.1f}% IRR)")
    strengths.append(f"{project['power_mw']:.0f} MW scale")

    for strength in strengths[:4]:
        p = tf.add_paragraph()
        p.text = f"• {strength}"
        p.font.size = Pt(10)
        p.font.color.rgb = COLORS["text"]
        p.space_before = Pt(4)

    # Considerations
    consid_box = slide.shapes.add_textbox(Inches(5.1), Inches(3), Inches(4.4), Inches(3))
    tf = consid_box.text_frame
    tf.word_wrap = True

    p = tf.paragraphs[0]
    p.text = "Considerations"
    p.font.size = Pt(12)
    p.font.bold = True
    p.font.color.rgb = COLORS["accent"]

    considerations = []
    if assumptions["revenue"]["contracted_share"] < 0.5:
        considerations.append(f"Merchant exposure ({(1 - assumptions['revenue']['contracted_share']) * 100:.0f}%)")
    if valuation.get("probability_of_cod") and valuation["probability_of_cod"] < 0.7:
        considerations.append(f"Development risk ({valuation['probability_of_cod'] * 100:.0f}% completion)")
    considerations.append("Monitor interconnection progress")

    for consid in considerations[:4]:
        p = tf.add_paragraph()
        p.text = f"• {consid}"
        p.font.size = Pt(10)
        p.font.color.rgb = COLORS["text"]
        p.space_before = Pt(4)


def render_ic_presentation(
    document_data: dict[str, Any],
    config: dict[str, Any],
    charts: dict[str, str] | None = None,
) -> bytes:
    """Render IC Presentation as PPTX.

    Args:
        document_data: Aggregated document data
        config: Document configuration
        charts: Optional dict of chart names to base64 PNG strings (not used for PPTX currently)

    Returns:
        PPTX document as bytes
    """
    prs = Presentation()
    prs.slide_width = Inches(10)
    prs.slide_height = Inches(7.5)

    # Add slides
    _add_title_slide(prs, document_data, config)
    _add_highlights_slide(prs, document_data, 2)
    _add_project_slide(prs, document_data, 3)
    _add_financials_slide(prs, document_data, 4)
    _add_sources_uses_slide(prs, document_data, 5)
    _add_credit_slide(prs, document_data, 6)
    _add_risk_slide(prs, document_data, 7)
    _add_scenarios_slide(prs, document_data, 8)
    _add_recommendation_slide(prs, document_data, 9)

    # Save to bytes
    buffer = io.BytesIO()
    prs.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
