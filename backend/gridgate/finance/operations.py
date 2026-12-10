"""Capex, revenue, operating cost and CFADS build (pre-financing)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .assumptions import AugmentationMode, FinancialAssumptions
from .timeline import Timeline


@dataclass
class OperatingBuild:
    dev_spend: np.ndarray
    capex: np.ndarray
    capacity_ratio: np.ndarray
    contracted: np.ndarray  # 1.0 when the period is inside the contract tenor
    toll_revenue: np.ndarray
    merchant_revenue: np.ndarray
    revenue: np.ndarray
    fixed_om: np.ndarray
    variable_om: np.ndarray
    insurance: np.ndarray
    property_tax: np.ndarray
    land_and_other: np.ndarray
    opex: np.ndarray
    ebitda: np.ndarray
    augmentation_capex: np.ndarray
    depreciation: np.ndarray
    taxable_income: np.ndarray
    tax: np.ndarray
    cfads: np.ndarray
    hard_cost_nominal: float


def escalation(rate: float, t: np.ndarray) -> np.ndarray:
    return (1.0 + rate) ** (t / 12.0)


def build_operations(a: FinancialAssumptions, tl: Timeline) -> OperatingBuild:
    n, t = tl.n, tl.t
    dev, con, ops = tl.is_dev, tl.is_con, tl.is_ops
    op_year = tl.op_year
    kw = a.technical.power_mw * 1000.0
    kwh = a.technical.energy_mwh * 1000.0

    # --- Development spend (future only; sunk spend is never re-counted) ---
    dev_spend = np.zeros(n)
    future_dev = a.development.remaining_spend + (
        a.development.carry_cost_per_delay_month * a.schedule.development_delay_months
    )
    if tl.dev_months > 0:
        dev_spend[dev] = future_dev / tl.dev_months
    else:
        dev_spend[tl.con_start] += future_dev

    # --- Construction capex: straight-line over construction, escalated ---
    c = a.construction
    capex = np.zeros(n)
    if tl.con_months > 0:
        capex[con] = (c.hard_cost_base * (1 + c.overrun_pct) / tl.con_months) * escalation(
            c.escalation_rate, t[con])
    hard_cost_nominal = float(capex.sum())

    # --- Capacity ratio (degradation / augmentation) ---
    tech = a.technical
    capacity_ratio = np.zeros(n)
    augmentation_capex = np.zeros(n)
    yrs_since = np.maximum(op_year - 1, 0)
    if tech.augmentation_mode == AugmentationMode.INCLUDED_IN_FIXED_OM:
        capacity_ratio[ops] = 1.0
    elif tech.augmentation_mode == AugmentationMode.NONE:
        capacity_ratio[ops] = (1 - tech.degradation_per_year) ** yrs_since[ops]
    else:
        k = tech.augmentation_interval_years
        capacity_ratio[ops] = (1 - tech.degradation_per_year) ** (yrs_since[ops] % k)
        restore_months = ops & (tl.ops_index % 12 == 0) & (op_year > 1) & ((op_year - 1) % k == 0)
        lost = 1 - (1 - tech.degradation_per_year) ** k
        augmentation_capex[restore_months] = (
            tech.augmentation_cost_per_kwh * kwh * lost * escalation(c.escalation_rate, t[restore_months])
        )

    # --- Revenue ---
    r = a.revenue
    contracted = (ops & (tl.ops_index < r.contract_tenor_years * 12)).astype(float)
    avail_factor = min(1.0, tech.availability / r.guaranteed_availability)
    toll = np.zeros(n)
    toll[ops] = (
        contracted[ops] * r.contracted_share * kw * r.toll_price_per_kw_month
        * (1 + r.toll_escalation) ** (op_year[ops] - 1) * capacity_ratio[ops] * avail_factor
    )
    merchant_share = np.where(contracted > 0, 1 - r.contracted_share, 1.0)
    if r.merchant_curve_per_kw_year:
        curve = np.array(r.merchant_curve_per_kw_year, dtype=float)
        idx = np.clip(op_year - 1, 0, len(curve) - 1)
        price = curve[idx]
    else:
        price = r.merchant_revenue_per_kw_year * escalation(r.merchant_escalation, t)
    merchant = np.zeros(n)
    merchant[ops] = (
        merchant_share[ops] * kw * price[ops] / 12.0 * capacity_ratio[ops]
        * tech.availability * (1 - r.merchant_haircut)
    )
    revenue = toll + merchant

    # --- Operating costs ---
    o = a.opex
    esc = escalation(o.escalation_rate, t)
    opsf = ops.astype(float)
    fixed_om = opsf * o.fixed_om_per_kw_year * kw / 12.0 * esc
    discharged_mwh = tech.cycles_per_year / 12.0 * tech.energy_mwh * capacity_ratio * tech.availability
    variable_om = opsf * o.variable_om_per_mwh * discharged_mwh * esc
    # Percent-of-capex costs use the valuation-date hard cost, escalated by the
    # opex escalator (avoids compounding capex and opex escalation together).
    capex_base = c.hard_cost_base * (1 + c.overrun_pct)
    insurance = opsf * o.insurance_pct_of_capex * capex_base / 12.0 * esc
    property_tax = opsf * o.property_tax_pct_of_capex * capex_base / 12.0 * esc
    land_and_other = opsf * (o.land_lease_per_year + o.other_fixed_per_year) / 12.0 * esc
    opex = fixed_om + variable_om + insurance + property_tax + land_and_other
    ebitda = revenue - opex

    # --- Tax (optional, unlevered basis: interest not deducted; see METHODOLOGY) ---
    depreciation = np.zeros(n)
    taxable = np.zeros(n)
    tax = np.zeros(n)
    if a.tax.enabled:
        dep_months = a.tax.depreciation_years * 12
        dep_mask = ops & (tl.ops_index < dep_months)
        depreciable = hard_cost_nominal + future_dev + a.development.spend_to_date
        depreciation[dep_mask] = depreciable / dep_months
        taxable = ebitda - depreciation
        nol = 0.0
        for i in np.nonzero(ops)[0]:
            ti = taxable[i]
            if ti < 0:
                nol += -ti
            else:
                used = min(nol, ti)
                nol -= used
                tax[i] = a.tax.rate * (ti - used)

    cfads = ebitda - tax - augmentation_capex
    return OperatingBuild(
        dev_spend=dev_spend, capex=capex, capacity_ratio=capacity_ratio, contracted=contracted,
        toll_revenue=toll, merchant_revenue=merchant, revenue=revenue, fixed_om=fixed_om,
        variable_om=variable_om, insurance=insurance, property_tax=property_tax,
        land_and_other=land_and_other, opex=opex, ebitda=ebitda,
        augmentation_capex=augmentation_capex, depreciation=depreciation, taxable_income=taxable,
        tax=tax, cfads=cfads, hard_cost_nominal=hard_cost_nominal,
    )
