"""Financial engine tests: invariants plus independent hand calculations.

All fixtures are synthetic; no external data is required.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pytest
from pydantic import ValidationError

from gridgate.demo.synthetic import synthetic_projects
from gridgate.finance.assumptions import FinancialAssumptions
from gridgate.finance.engine import run_model
from gridgate.finance.returns import xirr, xnpv
from gridgate.finance.sensitivities import delay_sensitivity, run_cases, tornado


def make(**over) -> FinancialAssumptions:
    """Simple synthetic project: flat economics so results can be hand-checked."""
    d = {
        "technical": {"power_mw": 100, "energy_mwh": 400, "availability": 1.0,
                      "augmentation_mode": "included_in_fixed_om"},
        "schedule": {"valuation_date": "2027-01-01", "development_months_remaining": 6,
                     "construction_months": 12, "operating_life_years": 20},
        "development": {"spend_to_date": 1_000_000, "remaining_spend": 1_200_000},
        "construction": {"epc_price": 100_000_000, "contingency_pct_of_epc": 0.0, "escalation_rate": 0.0},
        "revenue": {"merchant_revenue_per_kw_year": 150.0},
        "opex": {"fixed_om_per_kw_year": 30.0, "escalation_rate": 0.0},
        "financing": {"interest_rate": 0.06, "tenor_years": 10, "target_dscr": 1.3, "min_llcr": 1.3,
                      "max_ltc": 0.9, "upfront_fee_pct": 0.0, "dsra_months": 6, "lockup_dscr": 1.0},
    }
    for k, v in over.items():
        d.setdefault(k, {}).update(v)
    return FinancialAssumptions.model_validate(d)


def checks_ok(r: dict) -> None:
    failed = [c for c in r["checks"] if not c["passed"]]
    assert not failed, failed


# ---------------- returns ----------------

def test_xirr_and_xnpv_simple():
    d0, d1 = date(2027, 1, 1), date(2028, 1, 1)
    assert xirr([-100, 110], [d0, d1]) == pytest.approx(0.10, abs=1e-9)
    assert xnpv(0.10, [-100, 110], [d0, d1]) == pytest.approx(0.0, abs=1e-9)
    assert xirr([100, 50], [d0, d1]) is None


# ---------------- operations ----------------

def test_monthly_revenue_and_opex_hand_calc():
    r = run_model(make())
    arr = r["arrays"]
    cod = 18
    # 100,000 kW x 150 $/kW-yr / 12 = 1,250,000 per month; opex 100,000 x 30 / 12 = 250,000
    assert arr["revenue"][cod] == pytest.approx(1_250_000)
    assert arr["opex"][cod] == pytest.approx(250_000)
    assert arr["cfads"][cod] == pytest.approx(1_000_000)
    assert arr["revenue"][:cod].sum() == 0
    assert r["summary"]["cod_date"] == "2028-07-01"


def test_capex_and_development_timing():
    r = run_model(make())
    arr = r["arrays"]
    assert arr["dev_spend"][:6] == pytest.approx([200_000] * 6)
    assert arr["capex"][6:18] == pytest.approx([100_000_000 / 12] * 12)
    assert arr["capex"].sum() == pytest.approx(100_000_000)


def test_contract_revenue_stops_at_tenor():
    a = make(revenue={"contracted_share": 0.5, "toll_price_per_kw_month": 10.0, "contract_tenor_years": 5,
                      "guaranteed_availability": 1.0})
    arr = run_model(a)["arrays"]
    cod = 18
    assert arr["toll_revenue"][cod] == pytest.approx(0.5 * 100_000 * 10)
    assert arr["merchant_revenue"][cod] == pytest.approx(0.5 * 100_000 * 150 / 12)
    after = cod + 60
    assert arr["toll_revenue"][after] == 0
    assert arr["merchant_revenue"][after] == pytest.approx(100_000 * 150 / 12)


def test_augmentation_modes_do_not_double_count():
    inc = run_model(make())["arrays"]
    assert inc["augmentation_capex"].sum() == 0
    assert np.all(inc["capacity_ratio"][18:] == 1.0)
    exp = run_model(make(technical={"augmentation_mode": "explicit_capex", "degradation_per_year": 0.02,
                                    "augmentation_interval_years": 5, "augmentation_cost_per_kwh": 200}))
    arr = exp["arrays"]
    assert arr["augmentation_capex"].sum() > 0
    assert arr["capacity_ratio"][18 + 12] == pytest.approx(0.98)
    assert arr["capacity_ratio"][18 + 60] == pytest.approx(1.0)  # restored after augmentation
    checks_ok(exp)


# ---------------- debt ----------------

def test_sculpted_debt_matches_closed_form_annuity():
    r = run_model(make())
    # Flat CFADS of 1,000,000/month, DSCR 1.3 -> DS = 769,230.77; PV at 0.5%/month over 120 months
    i, n = 0.06 / 12, 120
    expected = (1_000_000 / 1.3) * (1 - (1 + i) ** -n) / i
    assert r["summary"]["senior_debt"] == pytest.approx(expected, rel=1e-9)
    assert r["summary"]["binding_debt_constraint"] in ("dscr", "llcr")
    assert r["summary"]["min_annual_dscr"] == pytest.approx(1.3)
    assert r["summary"]["llcr_at_cod"] == pytest.approx(1.3)
    checks_ok(r)


def test_debt_schedule_reconciles_independently():
    r = run_model(make())
    arr = r["arrays"]
    bal = arr["debt_opening"][18]
    for t in range(18, 18 + 120):
        interest = bal * 0.06 / 12
        assert arr["interest"][t] == pytest.approx(interest, rel=1e-9)
        bal -= arr["debt_service"][t] - interest
    assert bal == pytest.approx(0, abs=1e-4)
    assert arr["debt_closing"][-1] == pytest.approx(0, abs=1e-4)


def test_ltc_constraint_binds():
    r = run_model(make(financing={"max_ltc": 0.3}))
    s = r["summary"]
    assert s["binding_debt_constraint"] == "ltc"
    assert s["senior_debt"] == pytest.approx(0.3 * s["total_uses"], rel=1e-6)
    assert s["min_annual_dscr"] > 1.3
    checks_ok(r)


def test_user_cap_binds():
    r = run_model(make(financing={"max_debt_amount": 10_000_000}))
    assert r["summary"]["senior_debt"] == pytest.approx(10_000_000)
    assert r["summary"]["binding_debt_constraint"] == "user_cap"
    checks_ok(r)


def test_level_amortization_constant_payment():
    r = run_model(make(financing={"amortization": "level"}))
    ds = r["arrays"]["debt_service"][18:138]
    assert np.allclose(ds, ds[0])
    assert r["summary"]["min_annual_dscr"] == pytest.approx(1.3)
    checks_ok(r)


def test_sources_equal_uses_and_idc_positive():
    r = run_model(make())
    assert sum(r["sources"].values()) == pytest.approx(sum(r["uses"].values()), abs=0.01)
    assert r["uses"]["interest_during_construction"] > 0
    assert r["uses"]["dsra_initial_funding"] == pytest.approx(r["arrays"]["debt_service"][18:24].sum())


def test_unlevered_equity_equals_project_cash_flow():
    r = run_model(make(financing={"debt_enabled": False}))
    arr = r["arrays"]
    assert np.allclose(arr["equity_cf"], arr["project_cf"])
    assert r["summary"]["equity_irr"] == pytest.approx(r["summary"]["project_irr"])


def test_sunk_cost_does_not_change_forward_returns():
    a = run_model(make(development={"spend_to_date": 0}))
    b = run_model(make(development={"spend_to_date": 5_000_000}))
    assert a["summary"]["project_npv"] == pytest.approx(b["summary"]["project_npv"])
    assert a["summary"]["project_irr"] == pytest.approx(b["summary"]["project_irr"])
    checks_ok(b)


def test_lockup_traps_and_releases_cash():
    r = run_model(make(financing={"lockup_dscr": 1.5}))  # above achievable DSCR of 1.3
    arr = r["arrays"]
    assert arr["lockup_trap"].sum() > 0
    assert arr["lockup_closing"][-1] == 0
    assert arr["distributions"][18:30].sum() == 0
    checks_ok(r)


def test_equity_cure_when_cfads_negative():
    r = run_model(make(revenue={"merchant_revenue_per_kw_year": 10.0}, financing={"debt_enabled": False}))
    assert r["arrays"]["equity_cure"].sum() > 0
    assert any("cure" in w for w in r["warnings"])
    checks_ok(r)


def test_tax_reduces_cfads_and_reconciles():
    pre = run_model(make())
    post = run_model(make(tax={"enabled": True, "rate": 0.21, "depreciation_years": 10}))
    assert post["arrays"]["tax"].sum() > 0
    assert post["arrays"]["tax"].min() >= 0
    assert post["summary"]["project_npv"] < pre["summary"]["project_npv"]
    checks_ok(post)


# ---------------- valuation ----------------

def test_probability_weighting_applied_once():
    r = run_model(make(valuation={"probability_of_cod": 0.4, "failure_spend_fraction": 0.5},
                       development={"recoverable_deposits": 200_000}))
    v = r["valuation"]
    assert v["risk_adjusted_npv"] == pytest.approx(0.4 * v["npv_if_cod_achieved"] + 0.6 * v["npv_if_withdrawn"])
    assert v["npv_if_cod_achieved"] == pytest.approx(r["summary"]["project_npv"])
    # withdrawal: 3 of 6 dev months spent (600k), 200k recovered, plus 1m sunk
    assert v["capital_loss_if_withdrawn_undiscounted"] == pytest.approx(1_000_000 + 600_000 - 200_000)


def test_delay_moves_cod_and_adds_carry_cost():
    a = make(development={"carry_cost_per_delay_month": 50_000})
    rows = delay_sensitivity(a, (0, 6, 12))
    assert rows[0]["cod_date"] == "2028-07-01"
    assert rows[1]["cod_date"] == "2029-01-01"
    assert rows[2]["additional_development_spend"] == 600_000
    assert rows[2]["project_npv"] < rows[0]["project_npv"]


def test_cases_and_tornado_run():
    a = make()
    cases = {c["case"]: c for c in run_cases(a)}
    assert cases["downside"]["equity_npv"] < cases["base"]["equity_npv"] < cases["upside"]["equity_npv"]
    rows = tornado(a)
    assert rows[0]["swing"] >= rows[-1]["swing"]


# ---------------- validation ----------------

def test_rejects_inconsistent_inputs():
    with pytest.raises(ValidationError):
        make(financing={"tenor_years": 25})
    with pytest.raises(ValidationError):
        make(schedule={"valuation_date": "2027-01-15"})
    with pytest.raises(ValidationError):
        make(revenue={"contracted_share": 0.5, "contract_tenor_years": 0})


@pytest.mark.parametrize("project", synthetic_projects(), ids=lambda p: p["code"])
def test_all_synthetic_projects_pass_checks(project):
    r = run_model(FinancialAssumptions.model_validate(project["assumptions"]))
    checks_ok(r)
    assert project["is_synthetic"] is True
