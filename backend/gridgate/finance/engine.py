"""Canonical monthly project finance engine.

``run_model`` is the single source of financial results for the API, the UI and
the Excel export. Steps:

1. Build the timeline and the pre-financing operating model (operations.py).
2. Size senior debt as the lowest of the DSCR, LLCR, loan-to-cost and
   user-cap constraints. LTC depends on total uses, which depend on the debt
   (fees, interest during construction, DSRA), so it is solved by fixed point.
3. Fund construction equity-first, then debt; interest during construction is
   paid from draws (i.e. funded as a use).
4. Run the operating-period debt schedule, DSRA and distribution lock-up
   waterfall.
5. Compute returns, credit metrics, development-stage valuation and checks.

Interest convention: monthly rate = annual nominal rate / 12, applied to the
opening balance. Discounting of returns: Actual/365 (Excel XNPV/XIRR).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np

from .assumptions import Amortization, FinancialAssumptions
from .operations import OperatingBuild, build_operations
from .returns import xirr, xnpv
from .timeline import Timeline

ENGINE_VERSION = "0.1.0"
TOL = 0.01  # USD tolerance for reconciliation checks


class ModelError(ValueError):
    """Raised when inputs cannot produce a meaningful result."""


@dataclass
class Funding:
    debt: float
    ds_profile: np.ndarray  # scheduled debt service per tenor month
    dsra_initial: float
    fee: float
    idc: float
    interest_con: np.ndarray
    debt_draw: np.ndarray
    equity_con: np.ndarray
    reimbursement: float
    total_uses: float


def _fund(a: FinancialAssumptions, tl: Timeline, ob: OperatingBuild, debt: float,
          ds_unit: np.ndarray, d_dscr: float) -> Funding:
    f = a.financing
    n, i = tl.n, f.interest_rate / 12.0
    scale = debt / d_dscr if d_dscr > 0 else 0.0
    ds = ds_unit * scale
    dsra_initial = float(ds[: f.dsra_months].sum())
    fee = f.upfront_fee_pct * debt
    sunk = a.development.spend_to_date
    future_dev = float(ob.dev_spend.sum())
    capex_total = float(ob.capex.sum())
    base_uses = sunk + future_dev + capex_total + fee + dsra_initial

    idc = 0.0
    for _ in range(200):
        total = base_uses + idc
        e_req = total - debt - sunk - future_dev
        reimb = max(0.0, -e_req)
        e_req = max(0.0, e_req)
        bal = cum = 0.0
        ints, draws, eqs = np.zeros(n), np.zeros(n), np.zeros(n)
        for t in range(tl.con_start, tl.cod_index):
            interest = bal * i
            need = ob.capex[t] + interest
            if t == tl.con_start:
                need += fee + reimb
            if t == tl.cod_index - 1:
                need += dsra_initial
            eq = max(0.0, min(need, e_req - cum))
            cum += eq
            draw = need - eq
            bal += draw
            ints[t], draws[t], eqs[t] = interest, draw, eq
        new_idc = float(ints.sum())
        if abs(new_idc - idc) < 1e-7:
            idc = new_idc
            break
        idc = new_idc
    else:  # pragma: no cover - defensive
        raise ModelError("Interest during construction did not converge")

    return Funding(debt=debt, ds_profile=ds, dsra_initial=dsra_initial, fee=fee, idc=idc,
                   interest_con=ints, debt_draw=draws, equity_con=eqs, reimbursement=reimb,
                   total_uses=base_uses + idc)


def run_model(a: FinancialAssumptions) -> dict:
    s = a.schedule
    tl = Timeline(s.valuation_date, s.development_months_remaining + s.development_delay_months,
                  s.construction_months, s.operating_life_years * 12)
    ob = build_operations(a, tl)
    f = a.financing
    n, cod = tl.n, tl.cod_index
    i = f.interest_rate / 12.0
    warnings: list[str] = []

    # ---------------- Debt sizing ----------------
    tenor_m = f.tenor_years * 12 if f.debt_enabled else 0
    cf_t = ob.cfads[cod: cod + tenor_m]
    v = (1 + i) ** -np.arange(1, tenor_m + 1, dtype=float)
    if f.debt_enabled:
        if f.amortization == Amortization.SCULPTED:
            ds_unit = np.maximum(cf_t, 0.0) / f.target_dscr
        else:
            ds_unit = np.full(tenor_m, max(float(cf_t.min()), 0.0) / f.target_dscr)
        d_dscr = float((ds_unit * v).sum())
        pv_cfads_tenor = float((cf_t * v).sum())
        d_llcr = max(pv_cfads_tenor, 0.0) / f.min_llcr
        d_cap = f.max_debt_amount if f.max_debt_amount is not None else math.inf
        if (cf_t <= 0).any():
            warnings.append(f"{int((cf_t <= 0).sum())} months in the loan tenor have CFADS <= 0; "
                            "no debt service is scheduled in those months.")
    else:
        ds_unit = np.zeros(0)
        d_dscr = d_llcr = pv_cfads_tenor = 0.0
        d_cap = 0.0

    debt = min(d_dscr, d_llcr, d_cap)
    fund = _fund(a, tl, ob, debt, ds_unit, d_dscr)
    d_ltc = f.max_ltc * fund.total_uses if f.debt_enabled else 0.0
    for _ in range(200):
        d_ltc = f.max_ltc * fund.total_uses if f.debt_enabled else 0.0
        new_debt = min(d_dscr, d_llcr, d_cap, d_ltc)
        if abs(new_debt - debt) < 1e-4:
            debt = new_debt
            break
        debt = new_debt
        fund = _fund(a, tl, ob, debt, ds_unit, d_dscr)
    fund = _fund(a, tl, ob, debt, ds_unit, d_dscr)
    constraints = {"dscr": d_dscr, "llcr": d_llcr, "ltc": d_ltc}
    if math.isfinite(d_cap) and f.debt_enabled:
        constraints["user_cap"] = d_cap
    binding = min(constraints, key=lambda k: constraints[k]) if f.debt_enabled else "debt_disabled"

    # ---------------- Operating debt schedule ----------------
    ds = np.zeros(n)
    ds[cod: cod + tenor_m] = fund.ds_profile
    opening, interest, principal, closing = (np.zeros(n) for _ in range(4))
    bal = 0.0
    for t in range(n):
        opening[t] = bal
        if tl.is_con[t]:
            interest[t] = fund.interest_con[t]
            bal += fund.debt_draw[t]
        elif cod <= t < cod + tenor_m:
            interest[t] = bal * i
            principal[t] = ds[t] - interest[t]
            bal -= principal[t]
        closing[t] = bal
    if (principal[cod: cod + tenor_m] < -1e-9).any():
        warnings.append("Scheduled debt service is below interest in some months; "
                        "interest is capitalised in those months.")

    # ---------------- Waterfall ----------------
    dsra_open, dsra_draw, dsra_topup, dsra_release, dsra_close = (np.zeros(n) for _ in range(5))
    lock_trap, lock_release, lock_close, cure, dist = (np.zeros(n) for _ in range(5))
    dsra = 0.0
    lock = 0.0
    if cod > 0:
        dsra_topup[cod - 1] = fund.dsra_initial  # funded from sources at COD
        dsra_close[cod - 1] = fund.dsra_initial
    dsra = fund.dsra_initial
    for t in range(cod, n):
        dsra_open[t] = dsra
        avail = ob.cfads[t] - ds[t]
        if avail < 0:
            d = min(dsra, -avail)
            dsra -= d
            dsra_draw[t] = d
            avail += d
            if avail < 0:
                cure[t] = -avail
                avail = 0.0
        target = float(ds[t + 1: t + 1 + f.dsra_months].sum())
        if dsra > target:
            dsra_release[t] = dsra - target
            avail += dsra - target
            dsra = target
        elif dsra < target and avail > 0:
            top = min(target - dsra, avail)
            dsra_topup[t] = top
            dsra += top
            avail -= top
        lo = max(cod, t - 11)
        ds_win = ds[lo: t + 1].sum()
        if ds_win > 0 and ob.cfads[lo: t + 1].sum() / ds_win < f.lockup_dscr:
            lock_trap[t] = avail
            lock += avail
            avail = 0.0
        elif lock > 0:
            lock_release[t] = lock
            avail += lock
            lock = 0.0
        if t == n - 1:
            dsra_release[t] += dsra
            lock_release[t] += lock
            avail += dsra + lock
            dsra = lock = 0.0
        dsra_close[t] = dsra
        lock_close[t] = lock
        dist[t] = avail
    if cure.sum() > TOL:
        warnings.append(f"Equity cure injections of {cure.sum():,.0f} USD are required "
                        "(CFADS plus DSRA insufficient for debt service or costs).")
    if lock_trap.sum() > TOL:
        warnings.append("Distribution lock-up is triggered in at least one period.")

    # ---------------- Cash flows ----------------
    terminal = np.zeros(n)
    terminal[-1] = a.valuation.terminal_value
    reimb = np.zeros(n)
    reimb[tl.con_start] = fund.reimbursement
    project_cf = -ob.dev_spend - ob.capex + ob.cfads + terminal
    equity_contrib = ob.dev_spend + fund.equity_con + cure
    equity_dist = dist + reimb + terminal
    equity_cf = equity_dist - equity_contrib

    dates0 = [s.valuation_date, *tl.period_end]
    pcf0 = [0.0, *project_cf]
    ecf0 = [0.0, *equity_cf]
    val = a.valuation
    project_irr = xirr(pcf0, dates0)
    equity_irr = xirr(ecf0, dates0)
    project_npv = xnpv(val.project_discount_rate, pcf0, dates0)
    equity_npv = xnpv(val.equity_discount_rate, ecf0, dates0)

    # ---------------- Credit metrics ----------------
    dscr_m = np.where(ds > 0, ob.cfads / np.where(ds > 0, ds, 1), np.nan)
    annual_dscr = []
    for y in range(1, f.tenor_years + 1 if f.debt_enabled else 1):
        mask = (tl.op_year == y) & (ds > 0)
        if mask.any():
            annual_dscr.append({"operating_year": y, "cfads": float(ob.cfads[mask].sum()),
                                "debt_service": float(ds[mask].sum()),
                                "dscr": float(ob.cfads[mask].sum() / ds[mask].sum())})
    llcr_series = []
    for k in range(tenor_m):
        t = cod + k
        if opening[t] > 1:
            rem = ob.cfads[t: cod + tenor_m]
            vv = (1 + i) ** -np.arange(1, len(rem) + 1, dtype=float)
            llcr_series.append(float((rem * vv).sum() / opening[t]))
    plcr = None
    if debt > 0:
        rem = ob.cfads[cod:]
        vv = (1 + i) ** -np.arange(1, len(rem) + 1, dtype=float)
        plcr = float((rem * vv).sum() / debt)

    # ---------------- Development-stage valuation ----------------
    valuation = _dev_stage_valuation(a, tl, ob, project_cf, dates0)

    sources = {
        "senior_debt": debt,
        "equity_development_to_date": a.development.spend_to_date,
        "equity_future_development": float(ob.dev_spend.sum()),
        "equity_construction": float(fund.equity_con.sum()),
        "less_equity_reimbursed_at_close": -fund.reimbursement,
    }
    uses = {
        "development_to_date_sunk": a.development.spend_to_date,
        "future_development": float(ob.dev_spend.sum()),
        "construction_hard_costs": float(ob.capex.sum()),
        "interest_during_construction": fund.idc,
        "financing_fees": fund.fee,
        "dsra_initial_funding": fund.dsra_initial,
    }

    arrays = {
        "period": np.arange(n), "phase": tl.phase_labels(),
        "period_start": tl.period_start, "period_end": tl.period_end,
        "op_year": tl.op_year, "capacity_ratio": ob.capacity_ratio, "contracted": ob.contracted,
        "dev_spend": ob.dev_spend, "capex": ob.capex,
        "toll_revenue": ob.toll_revenue, "merchant_revenue": ob.merchant_revenue, "revenue": ob.revenue,
        "fixed_om": ob.fixed_om, "variable_om": ob.variable_om, "insurance": ob.insurance,
        "property_tax": ob.property_tax, "land_and_other": ob.land_and_other, "opex": ob.opex,
        "ebitda": ob.ebitda, "depreciation": ob.depreciation, "tax": ob.tax,
        "augmentation_capex": ob.augmentation_capex, "cfads": ob.cfads,
        "debt_draw": fund.debt_draw, "equity_construction": fund.equity_con,
        "debt_opening": opening, "interest": interest, "principal": principal,
        "debt_service": ds, "debt_closing": closing, "dscr": dscr_m,
        "dsra_opening": dsra_open, "dsra_draw": dsra_draw, "dsra_topup": dsra_topup,
        "dsra_release": dsra_release, "dsra_closing": dsra_close,
        "lockup_trap": lock_trap, "lockup_release": lock_release, "lockup_closing": lock_close,
        "equity_cure": cure, "distributions": dist, "equity_reimbursement": reimb,
        "terminal_value": terminal, "project_cf": project_cf,
        "equity_contributions": equity_contrib, "equity_cf": equity_cf,
    }

    total_dist = float(equity_dist.sum())
    total_contrib = float(equity_contrib.sum())
    dscr_vals = [d["dscr"] for d in annual_dscr]
    summary = {
        "cod_date": tl.cod_date.isoformat(),
        "ntp_date": tl.ntp_date.isoformat(),
        "model_end_date": tl.period_end[-1].isoformat(),
        "total_uses": fund.total_uses,
        "construction_hard_costs": float(ob.capex.sum()),
        "senior_debt": debt,
        "gearing_pct_of_uses": debt / fund.total_uses if fund.total_uses else 0.0,
        "binding_debt_constraint": binding,
        "debt_capacity_by_constraint": {k: (v if math.isfinite(v) else None) for k, v in constraints.items()},
        "min_annual_dscr": min(dscr_vals) if dscr_vals else None,
        "avg_annual_dscr": float(np.mean(dscr_vals)) if dscr_vals else None,
        "llcr_at_cod": (pv_cfads_tenor / debt) if debt > 0 else None,
        "min_llcr": min(llcr_series) if llcr_series else None,
        "plcr_at_cod": plcr,
        "project_irr": project_irr,
        "project_npv": project_npv,
        "equity_irr": equity_irr,
        "equity_npv": equity_npv,
        "equity_moic": (total_dist / total_contrib) if total_contrib > 0 else None,
        "equity_contributions_future": total_contrib,
        "equity_distributions": total_dist,
        "first_full_year_revenue": float(ob.revenue[cod: cod + 12].sum()),
        "first_full_year_ebitda": float(ob.ebitda[cod: cod + 12].sum()),
        "first_full_year_cfads": float(ob.cfads[cod: cod + 12].sum()),
        "return_basis": "nominal, " + ("after unlevered tax" if a.tax.enabled else "pre-tax")
        + ", forward-looking from valuation date (sunk costs excluded)",
    }

    years = np.array([d.year for d in tl.period_end])
    annual = []
    for y in sorted(set(years.tolist())):
        m = years == y
        row: dict = {"year": int(y)}
        for col in ("revenue", "opex", "ebitda", "tax", "cfads", "dev_spend", "capex", "interest", "principal",
                    "debt_service", "distributions", "project_cf", "equity_cf"):
            row[col] = float(np.asarray(arrays[col])[m].sum())
        row["debt_closing"] = float(closing[m][-1])
        row["dscr"] = row["cfads"] / row["debt_service"] if row["debt_service"] > 0 else None
        annual.append(row)

    result = {
        "annual": annual,
        "metadata": {
            "engine_version": ENGINE_VERSION,
            "run_at": datetime.now(UTC).isoformat(),
            "currency": a.currency,
            "convention": a.convention,
            "valuation_date": s.valuation_date.isoformat(),
            "interest_convention": "monthly rate = annual nominal / 12 on opening balance",
            "discounting_convention": "Actual/365 to valuation date (Excel XNPV/XIRR compatible)",
            "funding_convention": "equity first during construction, then debt; IDC funded from draws",
        },
        "summary": summary,
        "sources": sources,
        "uses": uses,
        "annual_dscr": annual_dscr,
        "valuation": valuation,
        "warnings": warnings,
        "arrays": arrays,
    }
    result["checks"] = run_checks(result, a, fund)
    return result


def _dev_stage_valuation(a: FinancialAssumptions, tl: Timeline, ob: OperatingBuild,
                         project_cf: np.ndarray, dates0: list) -> dict:
    """Two-branch probability-weighted valuation (success / withdrawal).

    The success branch is the full unlevered project cash flow. The withdrawal
    branch spends ``failure_spend_fraction`` of the remaining development
    months' spend, then recovers refundable deposits. The probability of COD is
    applied once; no further risk haircut is applied to the discount rate.
    """
    v = a.valuation
    p = v.probability_of_cod
    m = math.ceil(v.failure_spend_fraction * tl.dev_months) if tl.dev_months else 0
    fail_cf = np.zeros(tl.n)
    fail_cf[:m] = -ob.dev_spend[:m]
    fail_cf[max(m - 1, 0)] += a.development.recoverable_deposits
    f0 = [0.0, *fail_cf]
    p0 = [0.0, *project_cf]

    def rnpv(rate: float) -> tuple[float, float, float]:
        s_npv = xnpv(rate, p0, dates0)
        f_npv = xnpv(rate, f0, dates0)
        return s_npv, f_npv, p * s_npv + (1 - p) * f_npv

    s_npv, f_npv, r_npv = rnpv(v.project_discount_rate)
    _, _, r_hurdle = rnpv(v.acquisition_hurdle_rate)
    spent_before_fail = float(ob.dev_spend[:m].sum())
    sunk = a.development.spend_to_date
    rec = a.development.recoverable_deposits
    return {
        "method": "two-branch probability-weighted unlevered NPV; probability applied once",
        "probability_of_cod": p,
        "probability_source": a.provenance["valuation.probability_of_cod"].model_dump()
        if "valuation.probability_of_cod" in a.provenance else None,
        "npv_if_cod_achieved": s_npv,
        "npv_if_withdrawn": f_npv,
        "risk_adjusted_npv": r_npv,
        "max_acquisition_price_at_hurdle": r_hurdle,
        "acquisition_hurdle_rate": v.acquisition_hurdle_rate,
        "remaining_development_capital": float(ob.dev_spend.sum()),
        "development_spend_to_date": sunk,
        "recoverable_deposits": rec,
        "capital_loss_if_withdrawn_undiscounted": sunk + spent_before_fail - rec,
        "future_spend_at_risk_before_withdrawal": spent_before_fail,
        "note": "Model estimate from stated assumptions. An independent appraisal may differ.",
    }


def run_checks(result: dict, a: FinancialAssumptions, fund: Funding) -> list[dict]:
    arr = result["arrays"]
    checks: list[dict] = []

    def add(name: str, diff: float, desc: str, tol: float = TOL) -> None:
        checks.append({"name": name, "passed": bool(abs(diff) <= tol), "difference": float(diff),
                       "tolerance": tol, "description": desc})

    add("sources_equal_uses", sum(result["sources"].values()) - sum(result["uses"].values()),
        "Total sources minus total uses at COD")
    add("debt_drawn_equals_sized_debt", float(arr["debt_draw"].sum()) - fund.debt,
        "Construction draws equal the sized senior debt")
    add("debt_repaid_at_maturity", float(arr["debt_closing"][-1]),
        "Closing debt balance at end of model is zero")
    add("principal_reconciles", float(arr["principal"].sum()) - fund.debt,
        "Sum of principal repayments equals debt drawn")
    over = np.maximum(arr["principal"] - arr["debt_opening"], 0).sum()
    add("repayment_not_above_balance", float(over), "Principal never exceeds opening balance")
    not_dev = np.array([p != "development" for p in arr["phase"]])
    add("interest_calculation",
        float(np.abs(arr["interest"][not_dev]
                     - arr["debt_opening"][not_dev] * a.financing.interest_rate / 12).sum()),
        "Interest = opening balance x annual rate / 12 in every construction and operating month")
    cfads_rebuild = arr["revenue"] - arr["opex"] - arr["tax"] - arr["augmentation_capex"]
    add("cfads_reconciles", float(np.abs(cfads_rebuild - arr["cfads"]).sum()),
        "CFADS = revenue - opex - tax - maintenance capex")
    flow = (arr["cfads"] - arr["debt_service"] + arr["dsra_draw"] + arr["dsra_release"]
            - arr["dsra_topup"] - arr["lockup_trap"] + arr["lockup_release"] + arr["equity_cure"]
            - arr["distributions"])
    ops = np.array([p == "operations" for p in arr["phase"]])
    add("waterfall_reconciles", float(np.abs(flow[ops]).sum()),
        "CFADS - debt service +/- reserve movements + cures = distributions")
    dsra_roll = arr["dsra_opening"] + arr["dsra_topup"] - arr["dsra_draw"] - arr["dsra_release"] - arr["dsra_closing"]
    add("dsra_reconciles", float(np.abs(dsra_roll[ops]).sum()), "DSRA roll-forward")
    add("reserves_released_at_end", float(arr["dsra_closing"][-1] + arr["lockup_closing"][-1]),
        "No restricted cash remains at end of model")
    eq_rebuild = (arr["distributions"] + arr["equity_reimbursement"] + arr["terminal_value"]
                  - arr["dev_spend"] - arr["equity_construction"] - arr["equity_cure"])
    add("equity_cash_flow_reconciles", float(np.abs(eq_rebuild - arr["equity_cf"]).sum()),
        "Equity CF = distributions + reimbursements + terminal - contributions")
    proj_rebuild = arr["cfads"] - arr["dev_spend"] - arr["capex"] + arr["terminal_value"]
    add("project_cash_flow_reconciles", float(np.abs(proj_rebuild - arr["project_cf"]).sum()),
        "Project CF = CFADS - development - capex + terminal (excludes financing)")
    if a.financing.debt_enabled and a.financing.amortization == Amortization.SCULPTED and fund.debt > 0:
        d = arr["dscr"][~np.isnan(arr["dscr"])]
        add("sculpted_dscr_at_or_above_target", float(min(0.0, d.min() - a.financing.target_dscr)),
            "Every period's DSCR is at or above the target DSCR", tol=1e-6)
    return checks
