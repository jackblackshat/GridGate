"""Synthetic demonstration projects.

EVERY record here is SYNTHETIC. These are not real projects, queue positions,
costs or prices. Names are invented; counties are only used to make the demo
geographically plausible. Values are illustrative assumptions for exercising
the software and must not be used as market benchmarks.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import date
from typing import Any

SYNTHETIC_LABEL = "SYNTHETIC DEMO DATA - not a real project"

_DEMO_PROV = {
    "source": "GridGate synthetic demo generator",
    "data_status": "SYNTHETIC_DEMO",
    "notes": "Illustrative value for software demonstration only.",
}

# Common illustrative assumptions. Per-project overrides follow.
_BASE: dict[str, Any] = {
    "technical": {
        "power_mw": 100, "energy_mwh": 400, "round_trip_efficiency": 0.85, "availability": 0.97,
        "cycles_per_year": 365, "degradation_per_year": 0.02,
        "augmentation_mode": "included_in_fixed_om",
    },
    "schedule": {"valuation_date": "2027-01-01", "development_months_remaining": 18,
                 "construction_months": 14, "operating_life_years": 20},
    "development": {"spend_to_date": 1_500_000, "remaining_spend": 4_000_000,
                    "recoverable_deposits": 500_000, "carry_cost_per_delay_month": 60_000},
    "construction": {"epc_price": 92_000_000, "interconnection_upgrades": 6_000_000,
                     "owner_costs": 4_000_000, "contingency_pct_of_epc": 0.05, "escalation_rate": 0.02},
    "revenue": {"contracted_share": 0.5, "toll_price_per_kw_month": 15.5, "toll_escalation": 0.015,
                "contract_tenor_years": 10, "guaranteed_availability": 0.95,
                "merchant_revenue_per_kw_year": 135.0, "merchant_escalation": 0.02,
                "merchant_haircut": 0.10},
    "opex": {"fixed_om_per_kw_year": 22.0, "variable_om_per_mwh": 0.0, "insurance_pct_of_capex": 0.004,
             "property_tax_pct_of_capex": 0.008, "land_lease_per_year": 150_000,
             "other_fixed_per_year": 250_000, "escalation_rate": 0.025},
    "tax": {"enabled": False},
    "financing": {"debt_enabled": True, "interest_rate": 0.064, "upfront_fee_pct": 0.02,
                  "tenor_years": 12, "amortization": "sculpted", "target_dscr": 1.40,
                  "min_llcr": 1.40, "max_ltc": 0.65, "dsra_months": 6, "lockup_dscr": 1.10},
    "valuation": {"project_discount_rate": 0.08, "equity_discount_rate": 0.11,
                  "acquisition_hurdle_rate": 0.12, "terminal_value": 0.0,
                  "probability_of_cod": 0.5, "failure_spend_fraction": 0.5},
}


def _merge(base: dict, over: dict) -> dict:
    out = deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


# Probabilities of COD below are ILLUSTRATIVE placeholders that rise with stage.
# They are not estimates derived from queue data. Phase 4 replaces them with a
# documented historical cohort baseline once a queue dataset is imported.
_PROJECTS: list[dict[str, Any]] = [
    dict(code="SYN-01", name="Mesquite Draw Storage (Synthetic)", stage="site_control",
         county="Synthetic County A", state="TX", market="ERCOT", lat=31.9, lon=-102.1,
         developer="Demo Developer One", queue_status="not_in_queue",
         over={"technical": {"power_mw": 150, "energy_mwh": 600},
               "schedule": {"development_months_remaining": 42},
               "development": {"spend_to_date": 250_000, "remaining_spend": 6_500_000,
                               "recoverable_deposits": 0},
               "construction": {"epc_price": 140_000_000, "interconnection_upgrades": 10_000_000},
               "valuation": {"probability_of_cod": 0.10}}),
    dict(code="SYN-02", name="Bluebonnet Flats BESS (Synthetic)", stage="interconnection_application",
         county="Synthetic County B", state="TX", market="ERCOT", lat=30.6, lon=-97.4,
         developer="Demo Developer One", queue_status="active",
         over={"schedule": {"development_months_remaining": 36},
               "development": {"spend_to_date": 700_000, "remaining_spend": 5_500_000,
                               "recoverable_deposits": 300_000},
               "valuation": {"probability_of_cod": 0.18}}),
    dict(code="SYN-03", name="Caprock Junction Storage (Synthetic)", stage="system_impact_study",
         county="Synthetic County C", state="TX", market="ERCOT", lat=33.5, lon=-101.8,
         developer="Demo Developer Two", queue_status="active",
         over={"technical": {"power_mw": 200, "energy_mwh": 400},
               "schedule": {"development_months_remaining": 30},
               "construction": {"epc_price": 120_000_000, "interconnection_upgrades": 14_000_000},
               "development": {"spend_to_date": 1_200_000, "remaining_spend": 4_800_000},
               "revenue": {"contracted_share": 0.0, "merchant_revenue_per_kw_year": 140.0},
               "valuation": {"probability_of_cod": 0.25}}),
    dict(code="SYN-04", name="Pecan Bayou Energy Reserve (Synthetic)", stage="facilities_study",
         county="Synthetic County D", state="TX", market="ERCOT", lat=31.7, lon=-99.0,
         developer="Demo Developer Two", queue_status="active",
         over={"schedule": {"development_months_remaining": 24},
               "development": {"spend_to_date": 2_100_000, "remaining_spend": 3_900_000,
                               "recoverable_deposits": 900_000},
               "valuation": {"probability_of_cod": 0.35}}),
    dict(code="SYN-05", name="Llano Crossing Storage (Synthetic)", stage="interconnection_agreement",
         county="Synthetic County E", state="TX", market="ERCOT", lat=30.75, lon=-98.7,
         developer="Demo Developer Three", queue_status="active",
         over={"schedule": {"development_months_remaining": 15},
               "development": {"spend_to_date": 3_400_000, "remaining_spend": 2_600_000,
                               "recoverable_deposits": 1_500_000},
               "revenue": {"contracted_share": 0.7, "toll_price_per_kw_month": 13.5,
                           "contract_tenor_years": 12},
               "valuation": {"probability_of_cod": 0.55}}),
    dict(code="SYN-06", name="Sabine Ridge BESS (Synthetic)", stage="permitting",
         county="Synthetic County F", state="TX", market="ERCOT", lat=31.3, lon=-94.0,
         developer="Demo Developer Three", queue_status="active",
         over={"technical": {"power_mw": 50, "energy_mwh": 100},
               "schedule": {"development_months_remaining": 12, "construction_months": 10},
               "construction": {"epc_price": 33_000_000, "interconnection_upgrades": 2_000_000,
                                "owner_costs": 1_500_000},
               "development": {"spend_to_date": 1_900_000, "remaining_spend": 1_200_000},
               "revenue": {"contracted_share": 0.0, "merchant_revenue_per_kw_year": 110.0},
               "opex": {"land_lease_per_year": 60_000, "other_fixed_per_year": 100_000},
               "valuation": {"probability_of_cod": 0.60}}),
    dict(code="SYN-07", name="Coastal Prairie Storage (Synthetic)", stage="financing",
         county="Synthetic County G", state="TX", market="ERCOT", lat=29.1, lon=-96.0,
         developer="Demo Developer One", queue_status="active",
         over={"schedule": {"development_months_remaining": 4},
               "development": {"spend_to_date": 5_200_000, "remaining_spend": 800_000,
                               "recoverable_deposits": 1_000_000},
               "revenue": {"contracted_share": 0.8, "contract_tenor_years": 15,
                           "toll_price_per_kw_month": 13.75},
               "financing": {"tenor_years": 15},
               "valuation": {"probability_of_cod": 0.85}}),
    dict(code="SYN-08", name="Red River Bend BESS (Synthetic)", stage="construction",
         county="Synthetic County H", state="TX", market="ERCOT", lat=33.7, lon=-96.6,
         developer="Demo Developer Two", queue_status="active",
         over={"schedule": {"development_months_remaining": 0, "construction_months": 8},
               "development": {"spend_to_date": 6_000_000, "remaining_spend": 0,
                               "recoverable_deposits": 0},
               "valuation": {"probability_of_cod": 0.95}}),
    dict(code="SYN-09", name="Hill Country Reserve (Synthetic)", stage="operating_asset",
         county="Synthetic County I", state="TX", market="ERCOT", lat=30.1, lon=-99.1,
         developer="Demo Developer Three", queue_status="operational",
         notes="Operating asset: remaining 17 years of cash flow valued unlevered; IRR is n/a "
               "because the model has no future investment outflow.",
         over={"schedule": {"development_months_remaining": 0, "construction_months": 0,
                            "operating_life_years": 17},
               "development": {"spend_to_date": 0, "remaining_spend": 0,
                               "recoverable_deposits": 0},
               "construction": {"epc_price": 0, "interconnection_upgrades": 0,
                                "owner_costs": 0, "contingency_pct_of_epc": 0},
               "financing": {"debt_enabled": False},
               "valuation": {"probability_of_cod": 1.0, "terminal_value": 0}}),
    dict(code="SYN-10", name="Dry Creek Storage (Synthetic, withdrawn)", stage="withdrawn",
         county="Synthetic County J", state="TX", market="ERCOT", lat=32.4, lon=-100.4,
         developer="Demo Developer One", queue_status="withdrawn",
         over={"schedule": {"development_months_remaining": 24},
               "development": {"spend_to_date": 1_800_000, "remaining_spend": 0,
                               "recoverable_deposits": 400_000},
               "valuation": {"probability_of_cod": 0.0}}),
]


def synthetic_projects(valuation_date: date | None = None) -> list[dict[str, Any]]:
    """Return synthetic project definitions with full financial assumptions."""
    out = []
    for p in _PROJECTS:
        assumptions = _merge(_BASE, p["over"])
        if valuation_date:
            assumptions["schedule"]["valuation_date"] = valuation_date.isoformat()
        assumptions["provenance"] = {
            k: dict(_DEMO_PROV) for k in (
                "construction.epc_price", "revenue.merchant_revenue_per_kw_year",
                "revenue.toll_price_per_kw_month", "opex.fixed_om_per_kw_year",
                "valuation.probability_of_cod", "financing.interest_rate",
            )
        }
        assumptions["provenance"]["valuation.probability_of_cod"]["notes"] = (
            "Illustrative stage-based placeholder, not derived from queue data."
        )
        rec = {k: v for k, v in p.items() if k != "over"}
        rec.update(is_synthetic=True, data_label=SYNTHETIC_LABEL,
                   power_mw=assumptions["technical"]["power_mw"],
                   energy_mwh=assumptions["technical"]["energy_mwh"],
                   assumptions=assumptions)
        out.append(rec)
    return out
