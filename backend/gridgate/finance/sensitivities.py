"""Scenario cases, delay sensitivities and one-way (tornado) sensitivities.

Scenario adjustments are ILLUSTRATIVE defaults that the user can override; they
are not market-calibrated stresses. Each run re-uses the canonical engine.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from .assumptions import FinancialAssumptions
from .engine import ModelError, run_model


class ScenarioAdjustment(BaseModel):
    """Changes applied on top of base assumptions to form a case."""

    delay_months: int = Field(0, ge=0, le=120)
    capex_overrun_pct: float = Field(0.0, ge=-0.5, le=2.0)
    merchant_haircut_add: float = Field(0.0, ge=-1, le=1)
    toll_price_pct: float = Field(0.0, ge=-1, le=2)
    opex_pct: float = Field(0.0, ge=-0.5, le=2)
    interest_rate_add: float = Field(0.0, ge=-0.1, le=0.2)
    availability_add: float = Field(0.0, ge=-0.5, le=0.5)


DEFAULT_CASES: dict[str, ScenarioAdjustment] = {
    "base": ScenarioAdjustment(),
    "downside": ScenarioAdjustment(delay_months=6, capex_overrun_pct=0.10, merchant_haircut_add=0.15,
                                   opex_pct=0.10, interest_rate_add=0.01, availability_add=-0.02),
    "upside": ScenarioAdjustment(capex_overrun_pct=-0.05, merchant_haircut_add=-0.05),
}


def apply_adjustment(a: FinancialAssumptions, adj: ScenarioAdjustment) -> FinancialAssumptions:
    d = a.model_dump()
    d["schedule"]["development_delay_months"] += adj.delay_months
    d["construction"]["overrun_pct"] = (1 + d["construction"]["overrun_pct"]) * (1 + adj.capex_overrun_pct) - 1
    d["revenue"]["merchant_haircut"] = min(1.0, max(0.0, d["revenue"]["merchant_haircut"] + adj.merchant_haircut_add))
    d["revenue"]["toll_price_per_kw_month"] *= 1 + adj.toll_price_pct
    for k in ("fixed_om_per_kw_year", "variable_om_per_mwh", "land_lease_per_year", "other_fixed_per_year"):
        d["opex"][k] *= 1 + adj.opex_pct
    d["financing"]["interest_rate"] = max(0.0, d["financing"]["interest_rate"] + adj.interest_rate_add)
    d["technical"]["availability"] = min(1.0, max(0.01, d["technical"]["availability"] + adj.availability_add))
    return FinancialAssumptions.model_validate(d)


KEY_METRICS = ("senior_debt", "min_annual_dscr", "llcr_at_cod", "project_irr", "project_npv",
               "equity_irr", "equity_npv", "equity_moic", "cod_date")


def _row(label: str, result: dict) -> dict[str, Any]:
    s = result["summary"]
    row = {"case": label, **{k: s[k] for k in KEY_METRICS}}
    row["risk_adjusted_npv"] = result["valuation"]["risk_adjusted_npv"]
    row["checks_passed"] = all(c["passed"] for c in result["checks"])
    return row


def run_cases(a: FinancialAssumptions, cases: dict[str, ScenarioAdjustment] | None = None) -> list[dict]:
    out = []
    for name, adj in (cases or DEFAULT_CASES).items():
        try:
            out.append(_row(name, run_model(apply_adjustment(a, adj))))
        except (ModelError, ValueError) as e:
            out.append({"case": name, "error": str(e)})
    return out


def delay_sensitivity(a: FinancialAssumptions, delays: tuple[int, ...] = (0, 6, 12, 18)) -> list[dict]:
    """Development delay (pushes NTP and COD; adds carry cost; escalation applies)."""
    out = []
    for m in delays:
        r = run_model(apply_adjustment(a, ScenarioAdjustment(delay_months=m)))
        row = _row(f"+{m} months", r)
        row["delay_months"] = m
        row["additional_development_spend"] = a.development.carry_cost_per_delay_month * m
        out.append(row)
    base = out[0]
    for row in out:
        for k in ("project_npv", "equity_npv", "risk_adjusted_npv"):
            row[f"{k}_change"] = row[k] - base[k]
    return out


TORNADO_INPUTS: dict[str, tuple[ScenarioAdjustment, ScenarioAdjustment]] = {
    "Capex +/-10%": (ScenarioAdjustment(capex_overrun_pct=-0.10), ScenarioAdjustment(capex_overrun_pct=0.10)),
    "Merchant haircut -/+10 pts": (ScenarioAdjustment(merchant_haircut_add=-0.10),
                                   ScenarioAdjustment(merchant_haircut_add=0.10)),
    "Toll price +/-10%": (ScenarioAdjustment(toll_price_pct=0.10), ScenarioAdjustment(toll_price_pct=-0.10)),
    "Opex -/+10%": (ScenarioAdjustment(opex_pct=-0.10), ScenarioAdjustment(opex_pct=0.10)),
    "Interest rate -/+100 bp": (ScenarioAdjustment(interest_rate_add=-0.01),
                                ScenarioAdjustment(interest_rate_add=0.01)),
    "Delay 0 / +12 months": (ScenarioAdjustment(), ScenarioAdjustment(delay_months=12)),
}


def tornado(a: FinancialAssumptions, metric: str = "equity_npv") -> list[dict]:
    base = run_model(a)["summary"][metric]
    rows = []
    for label, (lo, hi) in TORNADO_INPUTS.items():
        v_lo = run_model(apply_adjustment(a, lo))["summary"][metric]
        v_hi = run_model(apply_adjustment(a, hi))["summary"][metric]
        rows.append({"input": label, "metric": metric, "base": base, "favourable": v_lo,
                     "adverse": v_hi, "swing": abs((v_lo or 0) - (v_hi or 0))})
    return sorted(rows, key=lambda r: -r["swing"])
