"""Generate charts for document embedding.

Creates matplotlib charts as base64-encoded PNG images for embedding
in HTML templates.
"""

from __future__ import annotations

import base64
import io
from typing import Any

import matplotlib
matplotlib.use("Agg")  # Non-interactive backend for server use
import matplotlib.pyplot as plt
import numpy as np

# Chart styling
CHART_COLORS = {
    "primary": "#1E3A5F",  # Dark blue
    "secondary": "#4A90A4",  # Teal
    "accent": "#F5A623",  # Orange
    "positive": "#27AE60",  # Green
    "negative": "#E74C3C",  # Red
    "neutral": "#7F8C8D",  # Gray
    "grid": "#E0E0E0",
}

FONT_CONFIG = {
    "family": "sans-serif",
    "size": 9,
}


def _setup_chart_style() -> None:
    """Configure matplotlib style for professional charts."""
    plt.rcParams.update({
        "font.family": FONT_CONFIG["family"],
        "font.size": FONT_CONFIG["size"],
        "axes.titlesize": 10,
        "axes.labelsize": 9,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 8,
        "figure.titlesize": 11,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.3,
        "grid.color": CHART_COLORS["grid"],
    })


def _fig_to_base64(fig: plt.Figure, dpi: int = 150) -> str:
    """Convert matplotlib figure to base64 PNG string."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight",
                facecolor="white", edgecolor="none")
    buf.seek(0)
    img_str = base64.b64encode(buf.read()).decode("utf-8")
    plt.close(fig)
    return f"data:image/png;base64,{img_str}"


def generate_dscr_chart(annual_dscr: list[dict[str, Any]], target_dscr: float = 1.3) -> str:
    """Generate DSCR bar chart by operating year.

    Args:
        annual_dscr: List of dicts with operating_year, cfads, debt_service, dscr
        target_dscr: Target DSCR line to draw

    Returns:
        Base64-encoded PNG image string
    """
    _setup_chart_style()

    if not annual_dscr:
        return ""

    # Filter to years with actual debt service
    data = [d for d in annual_dscr if d.get("dscr") is not None and d.get("debt_service", 0) > 0]
    if not data:
        return ""

    years = [d["operating_year"] for d in data]
    dscr_values = [d["dscr"] for d in data]

    fig, ax = plt.subplots(figsize=(8, 4))

    # Color bars based on whether they meet target
    colors = [CHART_COLORS["positive"] if v >= target_dscr else CHART_COLORS["negative"]
              for v in dscr_values]

    bars = ax.bar(years, dscr_values, color=colors, edgecolor="white", linewidth=0.5)

    # Target line
    ax.axhline(y=target_dscr, color=CHART_COLORS["accent"], linestyle="--",
               linewidth=1.5, label=f"Target DSCR ({target_dscr}x)")

    # 1.0x minimum line
    ax.axhline(y=1.0, color=CHART_COLORS["negative"], linestyle=":",
               linewidth=1, alpha=0.7, label="Breakeven (1.0x)")

    ax.set_xlabel("Operating Year")
    ax.set_ylabel("DSCR")
    ax.set_title("Debt Service Coverage Ratio by Year")
    ax.legend(loc="upper right")

    # Set y-axis to start at 0
    ax.set_ylim(bottom=0)

    # Format y-axis as multiplier
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x:.2f}x"))

    fig.tight_layout()
    return _fig_to_base64(fig)


def generate_cash_flow_chart(annual_dscr: list[dict[str, Any]]) -> str:
    """Generate CFADS and debt service stacked bar chart.

    Args:
        annual_dscr: List of dicts with operating_year, cfads, debt_service

    Returns:
        Base64-encoded PNG image string
    """
    _setup_chart_style()

    if not annual_dscr:
        return ""

    # Filter to years with actual values
    data = [d for d in annual_dscr if d.get("cfads") is not None]
    if not data:
        return ""

    years = [d["operating_year"] for d in data]
    cfads = [d["cfads"] / 1_000_000 for d in data]  # Convert to millions
    debt_service = [d.get("debt_service", 0) / 1_000_000 for d in data]

    fig, ax = plt.subplots(figsize=(8, 4))

    x = np.arange(len(years))
    width = 0.35

    bars1 = ax.bar(x - width/2, cfads, width, label="CFADS",
                   color=CHART_COLORS["primary"], edgecolor="white")
    bars2 = ax.bar(x + width/2, debt_service, width, label="Debt Service",
                   color=CHART_COLORS["secondary"], edgecolor="white")

    ax.set_xlabel("Operating Year")
    ax.set_ylabel("USD (millions)")
    ax.set_title("Cash Flow Available for Debt Service")
    ax.set_xticks(x)
    ax.set_xticklabels(years)
    ax.legend()

    fig.tight_layout()
    return _fig_to_base64(fig)


def generate_sources_uses_chart(sources: dict[str, float], uses: dict[str, float]) -> str:
    """Generate sources and uses waterfall/bar chart.

    Args:
        sources: Dict of funding sources and amounts
        uses: Dict of capital uses and amounts

    Returns:
        Base64-encoded PNG image string
    """
    _setup_chart_style()

    if not sources and not uses:
        return ""

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 5))

    # Sources pie chart
    source_labels = list(sources.keys())
    source_values = [v / 1_000_000 for v in sources.values()]
    source_colors = [CHART_COLORS["primary"], CHART_COLORS["secondary"],
                     CHART_COLORS["accent"], CHART_COLORS["neutral"]][:len(source_labels)]

    if source_values:
        wedges, texts, autotexts = ax1.pie(
            source_values, labels=source_labels, autopct=lambda p: f"${p * sum(source_values) / 100:.1f}m",
            colors=source_colors, startangle=90
        )
        ax1.set_title("Sources of Capital")

    # Uses pie chart
    use_labels = list(uses.keys())
    use_values = [v / 1_000_000 for v in uses.values()]
    use_colors = [CHART_COLORS["primary"], CHART_COLORS["secondary"],
                  CHART_COLORS["accent"], CHART_COLORS["neutral"],
                  CHART_COLORS["positive"]][:len(use_labels)]

    if use_values:
        wedges, texts, autotexts = ax2.pie(
            use_values, labels=use_labels, autopct=lambda p: f"${p * sum(use_values) / 100:.1f}m",
            colors=use_colors, startangle=90
        )
        ax2.set_title("Uses of Capital")

    fig.tight_layout()
    return _fig_to_base64(fig)


def generate_tornado_chart(tornado_data: list[dict[str, Any]], metric_name: str = "Equity NPV") -> str:
    """Generate tornado sensitivity chart.

    Args:
        tornado_data: List of dicts with variable, low, base, high values
        metric_name: Name of the metric being analyzed

    Returns:
        Base64-encoded PNG image string
    """
    _setup_chart_style()

    if not tornado_data:
        return ""

    # Sort by impact (difference between high and low)
    sorted_data = sorted(tornado_data,
                         key=lambda x: abs((x.get("high", 0) or 0) - (x.get("low", 0) or 0)),
                         reverse=True)[:10]  # Top 10 drivers

    if not sorted_data:
        return ""

    variables = [d.get("variable", d.get("name", "Unknown")) for d in sorted_data]
    base_value = sorted_data[0].get("base", 0) if sorted_data else 0

    # Calculate deltas from base
    low_deltas = [(d.get("low", base_value) or base_value) - base_value for d in sorted_data]
    high_deltas = [(d.get("high", base_value) or base_value) - base_value for d in sorted_data]

    fig, ax = plt.subplots(figsize=(8, 6))

    y_pos = np.arange(len(variables))

    # Plot bars
    for i, (low, high) in enumerate(zip(low_deltas, high_deltas)):
        if low < 0:
            ax.barh(i, low, color=CHART_COLORS["negative"], height=0.6, left=0)
        else:
            ax.barh(i, low, color=CHART_COLORS["positive"], height=0.6, left=0)

        if high > 0:
            ax.barh(i, high, color=CHART_COLORS["positive"], height=0.6, left=0)
        else:
            ax.barh(i, high, color=CHART_COLORS["negative"], height=0.6, left=0)

    ax.axvline(x=0, color=CHART_COLORS["neutral"], linewidth=1)

    ax.set_yticks(y_pos)
    ax.set_yticklabels(variables)
    ax.set_xlabel(f"Change in {metric_name} ($)")
    ax.set_title(f"Sensitivity Analysis: {metric_name}")

    # Format x-axis as millions
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"${x/1e6:.1f}m" if abs(x) >= 1e6 else f"${x/1e3:.0f}k"))

    ax.invert_yaxis()  # Largest impact at top
    fig.tight_layout()
    return _fig_to_base64(fig)


def generate_irr_waterfall(summary: dict[str, Any]) -> str:
    """Generate IRR waterfall showing project vs equity returns.

    Args:
        summary: Model result summary dict

    Returns:
        Base64-encoded PNG image string
    """
    _setup_chart_style()

    project_irr = summary.get("project_irr")
    equity_irr = summary.get("equity_irr")

    if project_irr is None:
        return ""

    fig, ax = plt.subplots(figsize=(6, 4))

    labels = ["Project IRR", "Leverage Effect", "Equity IRR"]
    values = [
        project_irr * 100,  # As percentage
        ((equity_irr or project_irr) - project_irr) * 100,
        (equity_irr or project_irr) * 100,
    ]

    colors = [CHART_COLORS["primary"], CHART_COLORS["accent"], CHART_COLORS["secondary"]]

    # Simple bar chart showing the components
    x_pos = [0, 1, 2]
    ax.bar(x_pos, values, color=colors, edgecolor="white", width=0.6)

    # Add value labels
    for i, v in enumerate(values):
        ax.text(i, v + 0.5, f"{v:.1f}%", ha="center", va="bottom", fontsize=9)

    ax.set_xticks(x_pos)
    ax.set_xticklabels(labels)
    ax.set_ylabel("IRR (%)")
    ax.set_title("Return Profile")
    ax.set_ylim(bottom=0, top=max(values) * 1.2)

    fig.tight_layout()
    return _fig_to_base64(fig)


def generate_risk_drivers_chart(risk_score: dict[str, Any]) -> str:
    """Generate horizontal bar chart of risk drivers.

    Args:
        risk_score: Risk score dict with drivers list

    Returns:
        Base64-encoded PNG image string
    """
    _setup_chart_style()

    drivers = risk_score.get("drivers", [])
    if not drivers:
        return ""

    fig, ax = plt.subplots(figsize=(7, 4))

    factors = [d["factor"] for d in drivers]
    scores = [d["score"] for d in drivers]
    weights = [d["weight"] for d in drivers]

    # Weighted contributions
    contributions = [s * w for s, w in zip(scores, weights)]

    y_pos = np.arange(len(factors))
    colors = [
        CHART_COLORS["positive"] if s < 40 else
        CHART_COLORS["accent"] if s < 70 else
        CHART_COLORS["negative"]
        for s in scores
    ]

    bars = ax.barh(y_pos, contributions, color=colors, height=0.6)

    # Add score labels
    for i, (bar, score) in enumerate(zip(bars, scores)):
        ax.text(bar.get_width() + 0.5, bar.get_y() + bar.get_height()/2,
                f"{score:.0f}", va="center", fontsize=8)

    ax.set_yticks(y_pos)
    ax.set_yticklabels(factors)
    ax.set_xlabel("Weighted Contribution to Risk Score")
    ax.set_title(f"Risk Drivers (Overall: {risk_score.get('overall_score', 0):.0f}/100)")
    ax.set_xlim(0, max(contributions) * 1.3)

    fig.tight_layout()
    return _fig_to_base64(fig)


def generate_all_charts(document_data: dict[str, Any]) -> dict[str, str]:
    """Generate all charts for a document.

    Args:
        document_data: Full document data dict

    Returns:
        Dict mapping chart names to base64 PNG strings
    """
    charts = {}

    # DSCR chart
    annual_dscr = document_data.get("annual_dscr", [])
    target_dscr = document_data.get("assumptions", {}).get("financing", {}).get("target_dscr", 1.3)
    if annual_dscr:
        charts["dscr"] = generate_dscr_chart(annual_dscr, target_dscr)
        charts["cash_flow"] = generate_cash_flow_chart(annual_dscr)

    # Sources and uses
    sources_uses = document_data.get("sources_uses", {})
    if sources_uses:
        charts["sources_uses"] = generate_sources_uses_chart(
            sources_uses.get("sources", {}),
            sources_uses.get("uses", {})
        )

    # Tornado chart
    tornado_data = document_data.get("tornado_data", [])
    if tornado_data:
        charts["tornado"] = generate_tornado_chart(tornado_data)

    # IRR waterfall
    model_result = document_data.get("model_result", {})
    summary = model_result.get("summary", {})
    if summary:
        charts["irr_waterfall"] = generate_irr_waterfall(summary)

    # Risk drivers
    risk_score = document_data.get("risk_score")
    if risk_score:
        charts["risk_drivers"] = generate_risk_drivers_chart(risk_score)

    return charts
