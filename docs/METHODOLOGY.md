# GridGate methodology

This document describes how GridGate calculates every number it shows. The canonical implementation is
`backend/gridgate/finance/`. The Excel export re-implements the same calculations as formulas, and the
test suite recalculates that workbook in LibreOffice and compares it with the Python engine.

Status legend: **Implemented** (v0.1) · **Planned** (later phase, not in the software yet).

---

## 1. Conventions (implemented)

| Topic | Convention |
|---|---|
| Currency | Nominal USD. |
| Periods | Monthly. Period `t` covers the calendar month `t` months after the valuation date (always the 1st of a month). Cash flows are dated at period end. |
| Phases | Development months (incl. any delay) → construction months → operating life. NTP = start of construction; COD = start of operations. |
| Escalation | Capex, merchant revenue and opex inputs are stated in valuation-date dollars and escalate monthly: `(1 + r)^(t/12)`. Tolling prices are stated at COD and step up once per contract year. |
| Interest | Monthly rate = annual nominal rate / 12, applied to the opening balance. |
| Discounting | XNPV / XIRR with Actual/365 day count, re-based to the valuation date. Identical to Excel's functions. |
| Sunk costs | Development spend to date is sunk: it appears in sources & uses and in capital-at-risk, but **never** in forward NPV/IRR. |
| Tax | Off by default (returns are pre-tax). When enabled: unlevered tax on EBITDA − straight-line depreciation, with NOL carry-forward. Interest is not deducted (conservative, avoids a sizing circularity). No tax credits are applied. Not tax advice. |

## 2. Operating model (implemented)

```
Capacity ratio  = 1 if augmentation is included in fixed O&M (NLR ATB methodology)
                = (1 − degradation)^(op_year − 1) if no augmentation
                = (1 − degradation)^((op_year − 1) mod interval) with periodic augmentation capex
Toll revenue    = contracted share × kW × toll $/kW-month × (1+esc)^(contract year−1)
                  × capacity ratio × min(1, availability / guaranteed availability)
Merchant revenue= (1 − contracted share while contracted, else 1) × kW × merchant $/kW-yr / 12
                  × escalation × capacity ratio × availability × (1 − haircut)
Opex            = fixed O&M + variable O&M (per MWh discharged) + insurance + property tax
                  + land lease + other fixed, escalated
CFADS           = revenue − opex − cash tax − augmentation capex
```

* **No double counting of capacity.** Contracted and merchant revenue apply to complementary shares of the
  same capacity; the shares always sum to one.
* **No double counting of augmentation.** In `included_in_fixed_om` mode (the NLR 2025 ATB approach, where
  fixed O&M includes augmentation that maintains rated capacity over a 15-year life) the model applies no
  degradation and no augmentation capex. Explicit augmentation capex is only possible in a different mode.
* **Merchant revenue is net of charging cost.** GridGate does not dispatch the battery; it expects net
  revenue forecasts from a separate dispatch or market model. Round-trip efficiency is recorded for
  documentation only.

## 3. Construction funding and sources & uses (implemented)

* Hard costs = EPC × (1 + contingency) + interconnection upgrades + owner's costs, × (1 + overrun), spent
  straight-line over construction and escalated.
* Development spend is funded by equity as incurred.
* Construction is funded **equity first, then debt**. Interest during construction (IDC) is paid from
  draws, i.e. it is a use of funds. The upfront fee is paid at financial close; the DSRA is funded at COD.
* If debt exceeds the remaining construction need (high development equity), the excess reimburses equity
  at financial close and is shown as such.
* Check: total sources = total uses (sunk development + future development + hard costs + IDC + fees +
  initial DSRA).

## 4. Debt sizing (implemented)

Debt is **the lowest** of:

1. **DSCR capacity**. Sculpted: `PV_debt-rate( max(CFADS_m, 0) / target DSCR )` over the tenor;
   level: the annuity whose payment equals the weakest month's CFADS / target DSCR.
2. **LLCR capacity**: `PV_debt-rate(CFADS over tenor) / minimum LLCR`.
3. **Loan-to-cost**: `max LTC × total uses`. Total uses depend on the debt (fees, IDC, DSRA), so this is
   solved by fixed-point iteration together with the IDC loop.
4. **User cap**, if set.

There is no default gearing. Sculpted debt service is `max(CFADS,0)/target DSCR × (debt / DSCR capacity)`,
so the binding constraint scales the profile. Interest and principal are then rebuilt month by month, and
the closing balance at maturity is tested to be zero.

Ratios:

* **DSCR** = CFADS / scheduled debt service (interest + principal). Reported monthly and by operating year
  (sum of CFADS / sum of debt service within the tenor). The minimum and average annual DSCR are shown.
* **LLCR** = PV of CFADS over the remaining loan life at the debt rate / debt outstanding. Reported at COD
  and as the minimum over the tenor.
* **PLCR** = PV of CFADS over the remaining project life / debt at COD.

## 5. Cash waterfall (implemented)

Each operating month:

1. CFADS − scheduled debt service.
2. A shortfall is drawn from the **DSRA**; any remainder is recorded as an **equity cure** (and warned).
3. The DSRA target is the next *N* months of scheduled debt service. Excess is released; a shortfall is
   topped up from available cash.
4. **Lock-up:** if trailing-12-month DSCR (since COD) is below the lock-up ratio, cash is trapped in a
   lock-up account and released in the first month the test passes.
5. Remaining cash is distributed. In the final period all restricted balances are released.

Restricted balances (DSRA, lock-up) are never counted as equity distributions until released.
Cash sweep and refinancing are **planned**.

## 6. Returns (implemented)

* **Project (unlevered) cash flow** = CFADS − future development spend − hard costs + terminal value.
  Financing flows (IDC, fees, DSRA) are excluded.
* **Equity cash flow** = distributions + equity reimbursement at close + terminal value − development spend −
  construction equity − cures.
* **Project IRR / Equity IRR** = XIRR of the respective flows. `n/a` when there is no sign change (e.g. an
  operating asset with no future investment).
* **NPV** = XNPV at the project / equity discount rate, valued at the valuation date.
* **MOIC** = total equity distributions / total equity contributions (future only).

## 7. Development-stage valuation (implemented)

A two-branch decision tree:

* **Success branch** (probability *p* of reaching COD): full unlevered project cash flow.
* **Withdrawal branch** (1 − *p*): the first `ceil(failure fraction × development months)` months of
  development spend are incurred, then recoverable deposits are returned.

`Risk-adjusted NPV = p × NPV(success) + (1 − p) × NPV(withdrawal)` at the project discount rate. The
probability is applied **once**; there is no extra discount-rate premium for the same risk.
`Maximum acquisition price` = the same risk-adjusted NPV at the buyer's hurdle rate. These are model
estimates, not appraisals.

**Where p comes from in v0.1:** it is an explicit input with provenance. In the demo it is an illustrative
stage-based placeholder. It is **not** derived from queue data until the survival-analysis module exists.

## 8. Development capital at risk (implemented)

From the per-project cost ledger (each cost is `incurred`, `committed` or `planned`, and optionally
refundable):

* Capital deployed = incurred.
* Remaining development spend = committed + planned (planned is discretionary until committed).
* Loss if withdrawn today = incurred + committed − refundable.
* Capital to next milestone = unpaid costs tagged to the next pending lifecycle stage.

## 9. Scenarios and sensitivities (implemented)

Every case is a complete engine re-run (no linear approximations):

* **Cases**: base, downside (+6 months delay, +10% capex, +15 pt merchant haircut, +10% opex, +100 bp,
  −2 pt availability), upside (−5% capex, −5 pt haircut). These defaults are *illustrative*; the API accepts
  user-defined cases.
* **Delay**: +0/6/12/18 months: pushes NTP and COD, adds the carry cost per delay month, applies escalation.
* **Tornado**: one-way swings of capex, merchant haircut, toll price, opex, interest rate and delay on
  equity NPV.

## 10. Planned methods

* **Survival analysis (Phase 4):** Kaplan-Meier time to COD; Aalen-Johansen cumulative incidence with
  COD and withdrawal as competing events; active requests right-censored at the dataset cutoff; suspended
  requests handled by a documented, sensitivity-tested rule; cause-specific Cox models only if they beat a
  simple cohort baseline in temporal backtests (C-index, Brier score, calibration). No feature may use
  information from after the prediction date.
* **Monte Carlo (Phase 6):** configurable distributions (normal, lognormal, triangular, uniform, empirical
  bootstrap, discrete), documented correlations with a positive-semidefinite check, reproducible seeds,
  explicit percentile conventions.
* **Portfolio allocation (Phase 6):** MILP selection under budget, concentration and liquidity constraints,
  then a CVaR-penalised objective with an explained risk-aversion parameter.

## 11. Limitations

* Monthly granularity; no intra-month timing of draws or payments.
* Single senior facility; no mezzanine, tax equity, back-leverage or refinancing yet.
* Construction spend profile is straight-line.
* Taxes are simplified and off by default.
* The model does not assess transmission engineering, deliverability or the content of interconnection
  studies, and cannot say whether a project will receive interconnection.
* Timeline length is fixed at Excel export; re-export after changing month counts.
