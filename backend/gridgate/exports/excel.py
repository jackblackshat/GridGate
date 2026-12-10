"""Formula-driven Excel financial model export (XlsxWriter).

The workbook recomputes the monthly model with Excel formulas from the inputs
on the Assumptions sheet. Two values are passed from the Python engine as
inputs because they resolve a circularity (interest during construction and
loan-to-cost depend on the debt amount): the sized senior debt and the
construction equity requirement. The workbook re-derives every debt
constraint and checks that the debt input equals the lowest of them.

Scenario, delay and tornado tables are Python engine outputs (values), because
each case is a separate full model run; they are labelled as such.
"""

from __future__ import annotations

import io
import math
from datetime import UTC, datetime
from typing import Any

import xlsxwriter
from xlsxwriter.utility import xl_col_to_name

from ..finance.assumptions import FinancialAssumptions
from ..finance.engine import ENGINE_VERSION, run_model
from ..finance.sensitivities import delay_sensitivity, run_cases

FONT = "Arial"
FIRST = 6  # first data row (1-based) on the monthly sheet
MS = "'Monthly Model'"


class _Fmt:
    def __init__(self, wb: xlsxwriter.Workbook) -> None:
        def f(**kw: Any) -> Any:
            return wb.add_format({"font_name": FONT, "font_size": 9, **kw})
        self.title = f(bold=True, font_size=14)
        self.sub = f(italic=True, font_color="#555555")
        self.warn = f(bold=True, font_color="#C00000")
        self.h = f(bold=True, bottom=1, text_wrap=True, valign="bottom", bg_color="#F2F2F2")
        self.group = f(bold=True, font_color="#FFFFFF", bg_color="#3A3A3A")
        self.text = f()
        self.wrap = f(text_wrap=True, valign="top")
        self.bold = f(bold=True)
        money = "$#,##0;($#,##0);-"
        self.in_money = f(num_format=money, font_color="#0000FF", bg_color="#FFFFE0")
        self.in_pct = f(num_format="0.00%", font_color="#0000FF", bg_color="#FFFFE0")
        self.in_num = f(num_format="#,##0.00", font_color="#0000FF", bg_color="#FFFFE0")
        self.in_int = f(num_format="0", font_color="#0000FF", bg_color="#FFFFE0")
        self.in_text = f(font_color="#0000FF", bg_color="#FFFFE0")
        self.in_date = f(num_format="yyyy-mm-dd", font_color="#0000FF", bg_color="#FFFFE0")
        self.engine = f(num_format=money, font_color="#0B1A33", bold=True, bg_color="#E8ECF2")
        self.money = f(num_format=money)
        self.money_b = f(num_format=money, bold=True)
        self.pct = f(num_format="0.00%;(0.00%);-")
        self.x = f(num_format="0.000x")
        self.num = f(num_format="#,##0.0000")
        self.int = f(num_format="0")
        self.date = f(num_format="yyyy-mm-dd")
        self.link_money = f(num_format=money, font_color="#008000")
        self.link_pct = f(num_format="0.00%", font_color="#008000")
        self.link_x = f(num_format="0.000x", font_color="#008000")
        self.link_date = f(num_format="yyyy-mm-dd", font_color="#008000")
        self.ok = f(bold=True, font_color="#008000")
        self.bad = f(bold=True, font_color="#FF0000")


def _assumption_rows(a: FinancialAssumptions, result: dict) -> list[tuple]:
    """(name, label, value, unit, kind, provenance_key)."""
    t, s, d, c, r, o, x, fi, v = (a.technical, a.schedule, a.development, a.construction, a.revenue,
                                  a.opex, a.tax, a.financing, a.valuation)
    curve = r.merchant_curve_per_kw_year or []
    return [
        ("§", "Schedule"),
        ("ValDate", "Valuation date", s.valuation_date, "date", "date", None),
        ("DevBase", "Development months remaining (base)", s.development_months_remaining, "months", "int", None),
        ("Delay", "Development delay (scenario)", s.development_delay_months, "months", "int", None),
        ("ConMonths", "Construction months", s.construction_months, "months", "int", None),
        ("LifeYears", "Operating life", s.operating_life_years, "years", "int", None),
        ("§", "Technical"),
        ("PowerMW", "Power capacity", t.power_mw, "MW", "num", None),
        ("EnergyMWh", "Energy capacity", t.energy_mwh, "MWh", "num", None),
        ("RTE", "Round-trip efficiency (documentation; merchant revenue is net of charging)",
         t.round_trip_efficiency, "ratio", "pct", "technical.round_trip_efficiency"),
        ("Avail", "Availability", t.availability, "ratio", "pct", None),
        ("Cycles", "Cycles per year", t.cycles_per_year, "cycles/yr", "num", "technical.cycles_per_year"),
        ("Deg", "Capacity degradation per year", t.degradation_per_year, "ratio", "pct", None),
        ("AugMode", "Augmentation mode (included_in_fixed_om / explicit_capex / none)",
         t.augmentation_mode.value, "text", "text", "technical.augmentation_mode"),
        ("AugInt", "Augmentation interval", t.augmentation_interval_years, "years", "int", None),
        ("AugCost", "Augmentation cost", t.augmentation_cost_per_kwh, "$/kWh restored", "num", None),
        ("§", "Development costs"),
        ("Sunk", "Development spend to date (sunk)", d.spend_to_date, "USD", "money", None),
        ("DevRemaining", "Remaining development spend to NTP", d.remaining_spend, "USD", "money", None),
        ("Recoverable", "Recoverable deposits on withdrawal", d.recoverable_deposits, "USD", "money", None),
        ("Carry", "Carry cost per delay month", d.carry_cost_per_delay_month, "USD/month", "money", None),
        ("§", "Construction costs (valuation-date USD)"),
        ("EPC", "EPC price", c.epc_price, "USD", "money", "construction.epc_price"),
        ("Upgrades", "Interconnection upgrades", c.interconnection_upgrades, "USD", "money", None),
        ("OwnerCosts", "Owner's costs", c.owner_costs, "USD", "money", None),
        ("ContPct", "Contingency (% of EPC)", c.contingency_pct_of_epc, "ratio", "pct", None),
        ("CapexEsc", "Capex escalation", c.escalation_rate, "per year", "pct", None),
        ("Overrun", "Cost overrun (scenario)", c.overrun_pct, "ratio", "pct", None),
        ("§", "Revenue"),
        ("ContractShare", "Contracted share of capacity", r.contracted_share, "ratio", "pct", None),
        ("TollPrice", "Toll price at COD", r.toll_price_per_kw_month, "$/kW-month", "num",
         "revenue.toll_price_per_kw_month"),
        ("TollEsc", "Toll escalation (annual step per contract year)", r.toll_escalation, "per year", "pct", None),
        ("TenorYrs", "Contract tenor", r.contract_tenor_years, "years", "int", None),
        ("GuarAvail", "Guaranteed availability", r.guaranteed_availability, "ratio", "pct", None),
        ("MerchRev", "Net merchant + ancillary revenue", r.merchant_revenue_per_kw_year,
         "$/kW-yr, valuation-date", "num", "revenue.merchant_revenue_per_kw_year"),
        ("MerchEsc", "Merchant escalation", r.merchant_escalation, "per year", "pct", None),
        ("Haircut", "Merchant haircut", r.merchant_haircut, "ratio", "pct", None),
        ("UseCurve", "Use merchant curve (1 = yes)", 1 if curve else 0, "flag", "int", None),
        ("§", "Operating costs (valuation-date USD)"),
        ("FOM", "Fixed O&M", o.fixed_om_per_kw_year, "$/kW-yr", "num", "opex.fixed_om_per_kw_year"),
        ("VOM", "Variable O&M", o.variable_om_per_mwh, "$/MWh discharged", "num", "opex.variable_om_per_mwh"),
        ("InsPct", "Insurance (% of hard cost)", o.insurance_pct_of_capex, "per year", "pct", None),
        ("PropPct", "Property tax (% of hard cost)", o.property_tax_pct_of_capex, "per year", "pct", None),
        ("Lease", "Land lease", o.land_lease_per_year, "USD/yr", "money", None),
        ("OtherFixed", "Other fixed costs", o.other_fixed_per_year, "USD/yr", "money", None),
        ("OpexEsc", "Opex escalation", o.escalation_rate, "per year", "pct", None),
        ("§", "Tax"),
        ("TaxOn", "Tax enabled (1 = yes)", 1 if x.enabled else 0, "flag", "int", None),
        ("TaxRate", "Tax rate", x.rate, "ratio", "pct", None),
        ("DepYears", "Straight-line depreciation life", x.depreciation_years, "years", "int", None),
        ("§", "Financing"),
        ("DebtOn", "Debt enabled (1 = yes)", 1 if fi.debt_enabled else 0, "flag", "int", None),
        ("IntRate", "Interest rate (annual nominal; monthly = /12)", fi.interest_rate, "per year", "pct",
         "financing.interest_rate"),
        ("FeePct", "Upfront fee", fi.upfront_fee_pct, "of debt", "pct", None),
        ("DebtTenor", "Debt tenor from COD", fi.tenor_years, "years", "int", None),
        ("Amort", "Amortization (sculpted / level)", fi.amortization.value, "text", "text", None),
        ("TargetDSCR", "Target DSCR", fi.target_dscr, "x", "num", None),
        ("MinLLCR", "Minimum LLCR", fi.min_llcr, "x", "num", None),
        ("MaxLTC", "Maximum loan-to-cost", fi.max_ltc, "ratio", "pct", None),
        ("DebtCap", "User debt cap (blank = none)", fi.max_debt_amount if fi.max_debt_amount is not None else "",
         "USD", "money", None),
        ("DSRAm", "DSRA coverage", fi.dsra_months, "months of DS", "int", None),
        ("LockDSCR", "Lock-up DSCR (trailing 12m)", fi.lockup_dscr, "x", "num", None),
        ("§", "Valuation"),
        ("ProjRate", "Project discount rate", v.project_discount_rate, "per year", "pct", None),
        ("EqRate", "Equity discount rate", v.equity_discount_rate, "per year", "pct", None),
        ("Hurdle", "Acquisition hurdle rate", v.acquisition_hurdle_rate, "per year", "pct", None),
        ("Terminal", "Terminal value (nominal, end of life)", v.terminal_value, "USD", "money", None),
        ("PCOD", "Probability of reaching COD", v.probability_of_cod, "ratio", "pct",
         "valuation.probability_of_cod"),
        ("FailFrac", "Share of remaining dev months spent before withdrawal", v.failure_spend_fraction,
         "ratio", "pct", None),
        ("§", "Engine inputs (resolve the IDC / LTC circularity; checked on Model Checks)"),
        ("DebtIn", "Senior debt (sized by engine)", result["summary"]["senior_debt"], "USD", "engine", None),
        ("ConEquityIn", "Construction equity requirement (engine)", result["sources"]["equity_construction"],
         "USD", "engine", None),
        ("ReimbIn", "Equity reimbursed at financial close (engine)",
         -result["sources"]["less_equity_reimbursed_at_close"], "USD", "engine", None),
    ] + ([("§", "Merchant curve (nominal $/kW-yr by operating year)")]
         + [(f"Curve{i + 1}", f"Operating year {i + 1}", val, "$/kW-yr", "num", None)
            for i, val in enumerate(curve)] if curve else [])


def _write_assumptions(wb, fm: _Fmt, a: FinancialAssumptions, result: dict) -> None:
    ws = wb.add_worksheet("Assumptions")
    ws.set_column("A:A", 3)
    ws.set_column("B:B", 58)
    ws.set_column("C:C", 18)
    ws.set_column("D:D", 22)
    ws.set_column("E:E", 26)
    ws.set_column("F:F", 70)
    ws.write("B1", "Assumptions", fm.title)
    ws.write("B2", "Blue cells on a yellow fill are inputs. Bold navy cells on grey are engine-solved inputs. "
             "Edit inputs here; the monthly model recalculates.", fm.sub)
    ws.write_row("B4", ["Input", "Value", "Unit", "Evidence class", "Source / notes"], fm.h)
    row = 4
    curve_rows = []
    kinds = {"money": fm.in_money, "pct": fm.in_pct, "num": fm.in_num, "int": fm.in_int,
             "text": fm.in_text, "date": fm.in_date, "engine": fm.engine}
    for item in _assumption_rows(a, result):
        if item[0] == "§":
            row += 1
            ws.merge_range(row, 1, row, 5, item[1], fm.group)
            row += 1
            continue
        name, label, value, unit, kind, pkey = item
        ws.write(row, 1, label, fm.text)
        if kind == "date":
            ws.write_datetime(row, 2, datetime(value.year, value.month, value.day), kinds[kind])
        else:
            ws.write(row, 2, value, kinds[kind])
        ws.write(row, 3, unit, fm.text)
        prov = a.provenance.get(pkey) if pkey else None
        if kind == "engine":
            ws.write(row, 4, "MODEL_ESTIMATE", fm.text)
            ws.write(row, 5, "GridGate Python engine fixed-point solution; see Instructions.", fm.text)
        elif prov:
            ws.write(row, 4, prov.data_status.value, fm.text)
            note = "; ".join(x for x in (prov.source, prov.reference, prov.notes) if x)
            ws.write(row, 5, note, fm.text)
        else:
            ws.write(row, 4, "USER_INPUT", fm.text)
        wb.define_name(name, f"=Assumptions!$C${row + 1}")
        if name.startswith("Curve"):
            curve_rows.append(row + 1)
        row += 1
    if curve_rows:
        wb.define_name("CurveRange", f"=Assumptions!$C${curve_rows[0]}:$C${curve_rows[-1]}")
    else:
        row += 1
        ws.write(row, 1, "Merchant curve placeholder (unused)", fm.sub)
        ws.write(row, 2, 0, fm.in_num)
        wb.define_name("CurveRange", f"=Assumptions!$C${row + 1}:$C${row + 1}")
    # Derived scalars (formulas)
    row += 2
    ws.merge_range(row, 1, row, 5, "Derived (formulas)", fm.group)
    row += 1
    derived = [
        ("DevMonths", "Development months incl. delay", "=DevBase+Delay", fm.int),
        ("CODIdx", "COD period index", "=DevMonths+ConMonths", fm.int),
        ("NPeriods", "Model periods", "=CODIdx+LifeYears*12", fm.int),
        ("HardBase", "Hard cost base (valuation-date USD)", "=EPC*(1+ContPct)+Upgrades+OwnerCosts", fm.money),
        ("FutureDev", "Future development spend incl. delay carry", "=DevRemaining+Carry*Delay", fm.money),
        ("MRate", "Monthly interest rate", "=IntRate/12", fm.num),
        ("TenorM", "Debt tenor months", "=DebtOn*DebtTenor*12", fm.int),
        ("FailM", "Months of dev spend before withdrawal",
         "=IF(DevMonths=0,0,CEILING(FailFrac*DevMonths,1))", fm.int),
    ]
    for name, label, formula, f in derived:
        ws.write(row, 1, label, fm.text)
        ws.write_formula(row, 2, formula, f)
        wb.define_name(name, f"=Assumptions!$C${row + 1}")
        row += 1
    ws.freeze_panes(4, 0)


# Monthly model column definitions: (key, header, group, formula, format).
# Formula placeholders: {r} this row, {p} previous row, {K} column letter of key K,
# M_K absolute data range of key K.
def _monthly_columns() -> list[tuple[str, str, str, str, str]]:
    return [
        ("t", "Period", "Timeline", "={p_t}", "int"),
        ("Start", "Period start", "Timeline", "=EDATE(ValDate,{t}{r})", "date"),
        ("End", "Period end", "Timeline", "=EOMONTH(ValDate,{t}{r})", "date"),
        ("Dev", "Dev flag", "Timeline", "=IF({t}{r}<DevMonths,1,0)", "int"),
        ("Con", "Construction flag", "Timeline", "=IF(AND({t}{r}>=DevMonths,{t}{r}<CODIdx),1,0)", "int"),
        ("Ops", "Operations flag", "Timeline", "=IF({t}{r}>=CODIdx,1,0)", "int"),
        ("OpsIdx", "Months since COD", "Timeline", "=IF({Ops}{r}=1,{t}{r}-CODIdx,-1)", "int"),
        ("OpYear", "Operating year", "Timeline", "=IF({Ops}{r}=1,INT({OpsIdx}{r}/12)+1,0)", "int"),
        ("Final", "Final period flag", "Timeline", "=IF({t}{r}=NPeriods-1,1,0)", "int"),
        ("DevSpend", "Development spend", "Development & construction",
         "=IF({Dev}{r}=1,FutureDev/DevMonths,IF(AND(DevMonths=0,{t}{r}=DevMonths),FutureDev,0))", "money"),
        ("Capex", "Construction hard costs", "Development & construction",
         "=IF({Con}{r}=1,HardBase*(1+Overrun)/ConMonths*(1+CapexEsc)^({t}{r}/12),0)", "money"),
        ("CapRatio", "Capacity ratio", "Revenue",
         '=IF({Ops}{r}=0,0,IF(AugMode="included_in_fixed_om",1,IF(AugMode="none",(1-Deg)^({OpYear}{r}-1),'
         '(1-Deg)^MOD({OpYear}{r}-1,AugInt))))', "num"),
        ("Contracted", "In contract tenor", "Revenue", "=IF(AND({Ops}{r}=1,{OpsIdx}{r}<TenorYrs*12),1,0)", "int"),
        ("Toll", "Tolling revenue", "Revenue",
         "={Contracted}{r}*ContractShare*PowerMW*1000*TollPrice*(1+TollEsc)^({OpYear}{r}-1)*{CapRatio}{r}"
         "*MIN(1,Avail/GuarAvail)", "money"),
        ("MPrice", "Merchant price ($/kW-yr)", "Revenue",
         "=IF(UseCurve=1,INDEX(CurveRange,MIN(MAX({OpYear}{r},1),ROWS(CurveRange))),"
         "MerchRev*(1+MerchEsc)^({t}{r}/12))", "num"),
        ("Merchant", "Merchant revenue (net)", "Revenue",
         "={Ops}{r}*IF({Contracted}{r}=1,1-ContractShare,1)*PowerMW*1000*{MPrice}{r}/12*{CapRatio}{r}"
         "*Avail*(1-Haircut)", "money"),
        ("Revenue", "Total revenue", "Revenue", "={Toll}{r}+{Merchant}{r}", "money_b"),
        ("OEsc", "Opex escalation factor", "Operating costs", "=(1+OpexEsc)^({t}{r}/12)", "num"),
        ("FOMc", "Fixed O&M", "Operating costs", "={Ops}{r}*FOM*PowerMW*1000/12*{OEsc}{r}", "money"),
        ("VOMc", "Variable O&M", "Operating costs",
         "={Ops}{r}*VOM*Cycles/12*EnergyMWh*{CapRatio}{r}*Avail*{OEsc}{r}", "money"),
        ("Ins", "Insurance", "Operating costs", "={Ops}{r}*InsPct*HardBase*(1+Overrun)/12*{OEsc}{r}", "money"),
        ("Prop", "Property tax", "Operating costs", "={Ops}{r}*PropPct*HardBase*(1+Overrun)/12*{OEsc}{r}", "money"),
        ("LandO", "Land lease & other fixed", "Operating costs", "={Ops}{r}*(Lease+OtherFixed)/12*{OEsc}{r}", "money"),
        ("Opex", "Total opex", "Operating costs", "={FOMc}{r}+{VOMc}{r}+{Ins}{r}+{Prop}{r}+{LandO}{r}", "money_b"),
        ("EBITDA", "EBITDA", "CFADS", "={Revenue}{r}-{Opex}{r}", "money_b"),
        ("Aug", "Augmentation capex", "CFADS",
         '=IF(AND(AugMode="explicit_capex",{Ops}{r}=1,MOD({OpsIdx}{r},12)=0,{OpYear}{r}>1,'
         "MOD({OpYear}{r}-1,AugInt)=0),AugCost*EnergyMWh*1000*(1-(1-Deg)^AugInt)*(1+CapexEsc)^({t}{r}/12),0)",
         "money"),
        ("Dep", "Tax depreciation", "CFADS",
         "=IF(AND(TaxOn=1,{Ops}{r}=1,{OpsIdx}{r}<DepYears*12),"
         "(SUM(M_Capex)+SUM(M_DevSpend)+Sunk)/(DepYears*12),0)", "money"),
        ("Taxable", "Taxable income (unlevered)", "CFADS", "=TaxOn*{Ops}{r}*({EBITDA}{r}-{Dep}{r})", "money"),
        ("NOLo", "NOL opening", "CFADS", "={p_NOLc}", "money"),
        ("NOLu", "NOL used", "CFADS", "=MIN({NOLo}{r},MAX(0,{Taxable}{r}))", "money"),
        ("Tax", "Cash tax", "CFADS", "=TaxOn*{Ops}{r}*TaxRate*(MAX(0,{Taxable}{r})-{NOLu}{r})", "money"),
        ("NOLc", "NOL closing", "CFADS", "={NOLo}{r}+MAX(0,-{Taxable}{r})-{NOLu}{r}", "money"),
        ("CFADS", "CFADS", "CFADS", "={EBITDA}{r}-{Tax}{r}-{Aug}{r}", "money_b"),
        ("InTenor", "In debt tenor", "Debt sizing", "=IF(AND({Ops}{r}=1,{OpsIdx}{r}<TenorM),1,0)", "int"),
        ("DF", "Debt discount factor", "Debt sizing", "=IF({InTenor}{r}=1,(1+MRate)^-({OpsIdx}{r}+1),0)", "num"),
        ("DSUnit", "DS at target DSCR (unscaled)", "Debt sizing",
         '={InTenor}{r}*IF(Amort="sculpted",MAX({CFADS}{r},0)/TargetDSCR,LevelUnit)', "money"),
        ("DS", "Scheduled debt service", "Debt schedule", "={DSUnit}{r}*DebtScale", "money_b"),
        ("DOpen", "Debt opening balance", "Debt schedule", "={p_DClose}", "money"),
        ("Int", "Interest", "Debt schedule", "=IF({Dev}{r}=1,0,{DOpen}{r}*MRate)", "money"),
        ("Need", "Construction funding need", "Debt schedule",
         "={Con}{r}*({Capex}{r}+{Int}{r}+IF({t}{r}=DevMonths,Fee+ReimbIn,0)+IF({t}{r}=CODIdx-1,DSRAInit,0))",
         "money"),
        ("EqCon", "Construction equity", "Debt schedule",
         "={Con}{r}*MAX(0,MIN({Need}{r},ConEquityIn-{p_EqCum}))", "money"),
        ("EqCum", "Cumulative construction equity", "Debt schedule", "={p_EqCum}+{EqCon}{r}", "money"),
        ("Draw", "Debt drawdown", "Debt schedule", "={Con}{r}*({Need}{r}-{EqCon}{r})", "money"),
        ("Prin", "Principal repayment", "Debt schedule", "=IF({InTenor}{r}=1,{DS}{r}-{Int}{r},0)", "money"),
        ("DClose", "Debt closing balance", "Debt schedule", "={DOpen}{r}+{Draw}{r}-{Prin}{r}", "money_b"),
        ("DSCR", "Period DSCR", "Debt schedule", '=IF({DS}{r}>0,{CFADS}{r}/{DS}{r},"")', "x"),
        ("A1", "CFADS less debt service", "Cash waterfall", "={Ops}{r}*({CFADS}{r}-{DS}{r})", "money"),
        ("RsOpen", "DSRA opening", "Cash waterfall", "={Ops}{r}*{p_RsClose}", "money"),
        ("RsDraw", "DSRA draw", "Cash waterfall", "=IF({A1}{r}<0,MIN({RsOpen}{r},-{A1}{r}),0)", "money"),
        ("Cure", "Equity cure", "Cash waterfall", "={Ops}{r}*MAX(0,-({A1}{r}+{RsDraw}{r}))", "money"),
        ("A2", "Cash after DS", "Cash waterfall", "={Ops}{r}*MAX(0,{A1}{r}+{RsDraw}{r})", "money"),
        ("RsTarget", "DSRA target (next N months DS)", "Cash waterfall",
         '={Ops}{r}*SUMIFS(M_DS,M_t,">"&{t}{r},M_t,"<="&({t}{r}+DSRAm))', "money"),
        ("RsRel", "DSRA release", "Cash waterfall",
         "={Ops}{r}*MAX(0,{RsOpen}{r}-{RsDraw}{r}-{RsTarget}{r})", "money"),
        ("RsTop", "DSRA top-up", "Cash waterfall",
         "=IF({RsRel}{r}>0,0,MIN(MAX(0,{RsTarget}{r}-({RsOpen}{r}-{RsDraw}{r})),{A2}{r}))", "money"),
        ("A3", "Cash after DSRA", "Cash waterfall", "={A2}{r}+{RsRel}{r}-{RsTop}{r}", "money"),
        ("CFWin", "Trailing CFADS (lock-up test)", "Cash waterfall",
         '={Ops}{r}*SUMIFS(M_CFADS,M_t,">="&MAX(CODIdx,{t}{r}-11),M_t,"<="&{t}{r})', "money"),
        ("DSWin", "Trailing DS (lock-up test)", "Cash waterfall",
         '={Ops}{r}*SUMIFS(M_DS,M_t,">="&MAX(CODIdx,{t}{r}-11),M_t,"<="&{t}{r})', "money"),
        ("Lock", "Lock-up active", "Cash waterfall",
         "=IF({DSWin}{r}>0,IF({CFWin}{r}/{DSWin}{r}<LockDSCR,1,0),0)", "int"),
        ("LkOpen", "Lock-up account opening", "Cash waterfall", "={p_LkClose}", "money"),
        ("Trap", "Cash trapped", "Cash waterfall", "={Lock}{r}*{A3}{r}", "money"),
        ("LkRel", "Lock-up release", "Cash waterfall", "=IF(AND({Ops}{r}=1,{Lock}{r}=0),{LkOpen}{r},0)", "money"),
        ("Dist", "Distributions to equity", "Cash waterfall",
         "={Ops}{r}*({A3}{r}-{Trap}{r}+{LkRel}{r}+{Final}{r}*(({RsOpen}{r}-{RsDraw}{r}+{RsTop}{r}-{RsRel}{r})"
         "+({LkOpen}{r}+{Trap}{r}-{LkRel}{r})))", "money_b"),
        ("RsClose", "DSRA closing", "Cash waterfall",
         "=IF({Ops}{r}=1,(1-{Final}{r})*({RsOpen}{r}-{RsDraw}{r}+{RsTop}{r}-{RsRel}{r}),"
         "IF({t}{r}=CODIdx-1,DSRAInit,0))", "money"),
        ("LkClose", "Lock-up account closing", "Cash waterfall",
         "={Ops}{r}*(1-{Final}{r})*({LkOpen}{r}+{Trap}{r}-{LkRel}{r})", "money"),
        ("Term", "Terminal value", "Returns", "={Final}{r}*Terminal", "money"),
        ("ProjCF", "Project (unlevered) cash flow", "Returns",
         "={CFADS}{r}-{DevSpend}{r}-{Capex}{r}+{Term}{r}", "money_b"),
        ("EqIn", "Equity contributions", "Returns", "={DevSpend}{r}+{EqCon}{r}+{Cure}{r}", "money"),
        ("EqOut", "Equity distributions incl. reimbursement", "Returns",
         "={Dist}{r}+IF(AND({t}{r}=DevMonths,{Con}{r}=1),ReimbIn,0)+{Term}{r}", "money"),
        ("EqCF", "Equity cash flow", "Returns", "={EqOut}{r}-{EqIn}{r}", "money_b"),
        ("FailCF", "Withdrawal-branch cash flow", "Returns",
         "=IF({t}{r}<FailM,-{DevSpend}{r},0)+IF({t}{r}=MAX(FailM-1,0),Recoverable,0)", "money"),
    ]


def _write_monthly(wb, fm: _Fmt, n: int, synthetic_label: str | None) -> dict[str, str]:
    ws = wb.add_worksheet("Monthly Model")
    cols = _monthly_columns()
    letters = {k: xl_col_to_name(i) for i, (k, *_) in enumerate(cols)}
    last = FIRST + n - 1
    ranges = {f"R_{k}": f"${c}${FIRST}:${c}${last}" for k, c in letters.items()}
    fmts = {"int": fm.int, "date": fm.date, "money": fm.money, "money_b": fm.money_b, "num": fm.num, "x": fm.x}
    ws.write("A1", "Monthly Model", fm.title)
    ws.write("A2", "All columns are formulas driven by the Assumptions sheet. One row per month; "
             "cash flows dated at period end.", fm.sub)
    if synthetic_label:
        ws.write("A3", synthetic_label, fm.warn)
    prev_group = None
    for i, (_k, header, group, _, f) in enumerate(cols):
        if group != prev_group:
            ws.write(FIRST - 3, i, group, fm.group)
            prev_group = group
        ws.write(FIRST - 2, i, header, fm.h)
        ws.set_column(i, i, 11 if f in ("int",) else 14)
    ws.set_row(FIRST - 2, 36)
    for j in range(n):
        r = FIRST + j
        p = r - 1
        mapping: dict[str, Any] = {"r": r}
        mapping.update(letters)
        mapping.update(ranges)
        for k, c in letters.items():
            mapping[f"p_{k}"] = "0" if j == 0 else f"{c}{p}"
        mapping["p_t"] = "0" if j == 0 else f"{letters['t']}{p}+1"
        for i, (_k, _, _, formula, f) in enumerate(cols):
            ws.write_formula(r - 1, i, formula.format(**mapping), fmts[f])
    ws.freeze_panes(FIRST - 1, 3)
    # Range names for other sheets
    for k, c in letters.items():
        wb.define_name(f"M_{k}", f"={MS}!${c}${FIRST}:${c}${last}")
    return letters


def _write_debt_sizing(wb, fm: _Fmt, result: dict) -> None:
    ws = wb.add_worksheet("Debt Sizing")
    ws.set_column("B:B", 52)
    ws.set_column("C:E", 18)
    ws.write("B1", "Debt sizing and sources & uses", fm.title)
    ws.write("B2", "Debt = lowest of DSCR, LLCR, loan-to-cost and user cap. The debt amount is an engine "
             "input (circularity); the check below confirms it equals the lowest constraint.", fm.sub)
    rows = [
        ("LevelUnit", "Level DS per month at target DSCR (if level)",
         '=IF(TenorM=0,0,MAX(0,_xlfn.MINIFS(M_CFADS,M_InTenor,1))/TargetDSCR)', fm.money),
        ("DDSCR", "Debt capacity at target DSCR", "=SUMPRODUCT(M_DSUnit,M_DF)", fm.money),
        ("PVCFADS", "PV of CFADS over tenor at debt rate", "=SUMPRODUCT(M_CFADS,M_DF)", fm.money),
        ("DLLCR", "Debt capacity at minimum LLCR", "=IF(DebtOn=1,MAX(PVCFADS,0)/MinLLCR,0)", fm.money),
        ("Fee", "Upfront fee", "=FeePct*DebtIn", fm.money),
        ("DSRAInit", "DSRA initial funding (first N months DS)",
         '=SUMIFS(M_DS,M_OpsIdx,">=0",M_OpsIdx,"<"&DSRAm)', fm.money),
        ("IDC", "Interest during construction", "=SUMPRODUCT(M_Int,M_Con)", fm.money),
        ("TotalUses", "Total uses", "=Sunk+SUM(M_DevSpend)+SUM(M_Capex)+IDC+Fee+DSRAInit", fm.money_b),
        ("DLTC", "Debt capacity at maximum LTC", "=DebtOn*MaxLTC*TotalUses", fm.money),
        ("DCap", "User debt cap", '=IF(DebtCap="",DLTC+DDSCR+DLLCR+1,DebtCap)', fm.money),
        ("DMin", "Lowest constraint", "=IF(DebtOn=1,MIN(DDSCR,DLLCR,DLTC,DCap),0)", fm.money_b),
        ("DebtScale", "Debt service scale (debt / DSCR capacity)", "=IF(DDSCR>0,DebtIn/DDSCR,0)", fm.num),
    ]
    r = 4
    for name, label, formula, f in rows:
        ws.write(r, 1, label, fm.text)
        ws.write_formula(r, 2, formula, f)
        wb.define_name(name, f"='Debt Sizing'!$C${r + 1}")
        r += 1
    ws.write(r, 1, "Senior debt used in model (engine input)", fm.bold)
    ws.write_formula(r, 2, "=DebtIn", fm.link_money)
    r += 2
    ws.write_row(r, 1, ["Sources", "USD"], fm.h)
    src = [("Senior debt", "=SUM(M_Draw)"), ("Equity - development to date (sunk)", "=Sunk"),
           ("Equity - future development", "=SUM(M_DevSpend)"), ("Equity - construction", "=SUM(M_EqCon)"),
           ("Less equity reimbursed at close", "=-ReimbIn")]
    r += 1
    s0 = r
    for label, f in src:
        ws.write(r, 1, label, fm.text)
        ws.write_formula(r, 2, f, fm.money)
        r += 1
    ws.write(r, 1, "Total sources", fm.bold)
    ws.write_formula(r, 2, f"=SUM(C{s0 + 1}:C{r})", fm.money_b)
    wb.define_name("TotalSources", f"='Debt Sizing'!$C${r + 1}")
    r += 2
    ws.write_row(r, 1, ["Uses", "USD"], fm.h)
    uses = [("Development to date (sunk)", "=Sunk"), ("Future development", "=SUM(M_DevSpend)"),
            ("Construction hard costs", "=SUM(M_Capex)"), ("Interest during construction", "=IDC"),
            ("Financing fees", "=Fee"), ("DSRA initial funding", "=DSRAInit")]
    r += 1
    u0 = r
    for label, f in uses:
        ws.write(r, 1, label, fm.text)
        ws.write_formula(r, 2, f, fm.money)
        r += 1
    ws.write(r, 1, "Total uses", fm.bold)
    ws.write_formula(r, 2, f"=SUM(C{u0 + 1}:C{r})", fm.money_b)


def _npv_at(rate: str, col: str) -> str:
    # XNPV discounts to the first date in the range; re-base to the valuation date.
    return f"XNPV({rate},{col},M_End)/(1+{rate})^((INDEX(M_End,1)-ValDate)/365)"


def _write_returns(wb, fm: _Fmt) -> None:
    ws = wb.add_worksheet("Returns & Valuation")
    ws.set_column("B:B", 56)
    ws.set_column("C:C", 18)
    ws.write("B1", "Returns, credit metrics and development-stage valuation", fm.title)
    ws.write("B2", "Nominal, forward-looking from the valuation date; sunk costs excluded. "
             "XIRR/XNPV use Actual/365.", fm.sub)
    rows = [
        ("§", "Project (unlevered)"),
        ("ProjIRR", "Project IRR (XIRR)", '=IFERROR(XIRR(M_ProjCF,M_End),"n/a")', fm.pct),
        ("ProjNPV", "Project NPV at project discount rate", "=" + _npv_at("ProjRate", "M_ProjCF"), fm.money_b),
        ("§", "Equity (levered)"),
        ("EqIRR", "Equity IRR (XIRR)", '=IFERROR(XIRR(M_EqCF,M_End),"n/a")', fm.pct),
        ("EqNPV", "Equity NPV at equity discount rate", "=" + _npv_at("EqRate", "M_EqCF"), fm.money_b),
        ("EqMOIC", "Equity MOIC (distributions / contributions)",
         '=IF(SUM(M_EqIn)>0,SUM(M_EqOut)/SUM(M_EqIn),"n/a")', fm.x),
        ("§", "Credit"),
        ("MinDSCR", "Minimum annual DSCR (operating years in tenor)", '=IF(DebtIn>0,MIN(AnnualDSCR),"n/a")', fm.x),
        ("AvgDSCR", "Average annual DSCR", '=IF(DebtIn>0,AVERAGE(AnnualDSCR),"n/a")', fm.x),
        ("LLCR0", "LLCR at COD (PV CFADS over tenor / debt)", '=IF(DebtIn>0,PVCFADS/DebtIn,"n/a")', fm.x),
        ("PLCR0", "PLCR at COD (PV CFADS over life / debt)",
         '=IF(DebtIn>0,SUMPRODUCT(M_CFADS,M_Ops,(1+MRate)^-(M_OpsIdx+1))/DebtIn,"n/a")', fm.x),
        ("§", "Development-stage valuation (two-branch, probability applied once)"),
        ("NPVSucc", "NPV if COD achieved", "=ProjNPV", fm.money),
        ("NPVFail", "NPV if withdrawn", "=" + _npv_at("ProjRate", "M_FailCF"), fm.money),
        ("rNPV", "Risk-adjusted NPV", "=PCOD*NPVSucc+(1-PCOD)*NPVFail", fm.money_b),
        ("MaxPrice", "Maximum acquisition price at hurdle (risk-adjusted NPV at hurdle)",
         "=PCOD*" + _npv_at("Hurdle", "M_ProjCF") + "+(1-PCOD)*" + _npv_at("Hurdle", "M_FailCF"), fm.money),
        ("LossIfWd", "Capital loss if withdrawn (undiscounted)",
         "=Sunk+SUMPRODUCT(M_DevSpend,--(M_t<FailM))-Recoverable", fm.money),
    ]
    r = 3
    for item in rows:
        if item[0] == "§":
            r += 1
            ws.merge_range(r, 1, r, 2, item[1], fm.group)
            r += 1
            continue
        name, label, formula, f = item
        ws.write(r, 1, label, fm.text)
        ws.write_formula(r, 2, formula, f)
        wb.define_name(name, f"='Returns & Valuation'!$C${r + 1}")
        r += 1
    r += 1
    ws.write(r, 1, "Annual DSCR by operating year", fm.bold)
    r += 1
    ws.write_row(r, 1, ["Operating year", "CFADS", "Debt service", "DSCR"], fm.h)
    ws.set_column("D:E", 16)
    start = r + 1
    for y in range(1, 36):
        rr = r + y
        ws.write(rr, 1, y, fm.int)
        ws.write_formula(rr, 2, f"=SUMIFS(M_CFADS,M_OpYear,B{rr + 1},M_InTenor,1)", fm.money)
        ws.write_formula(rr, 3, f"=SUMIFS(M_DS,M_OpYear,B{rr + 1},M_InTenor,1)", fm.money)
        ws.write_formula(rr, 4, f'=IF(D{rr + 1}>0,C{rr + 1}/D{rr + 1},"")', fm.x)
    wb.define_name("AnnualDSCR", f"='Returns & Valuation'!$E${start + 1}:$E${start + 35}")


def _write_annual(wb, fm: _Fmt, start_year: int, end_year: int) -> None:
    ws = wb.add_worksheet("Annual Summary")
    ws.write("A1", "Annual summary (calendar years, from monthly model)", fm.title)
    lines = [("Revenue", "M_Revenue"), ("Opex", "M_Opex"), ("EBITDA", "M_EBITDA"), ("Cash tax", "M_Tax"),
             ("Augmentation capex", "M_Aug"), ("CFADS", "M_CFADS"), ("Development spend", "M_DevSpend"),
             ("Construction capex", "M_Capex"), ("Debt drawdown", "M_Draw"), ("Interest", "M_Int"),
             ("Principal", "M_Prin"), ("Debt service", "M_DS"), ("Distributions", "M_Dist"),
             ("Project cash flow", "M_ProjCF"), ("Equity cash flow", "M_EqCF")]
    ws.set_column("A:A", 24)
    ws.set_column(1, end_year - start_year + 1, 13)
    ws.write(2, 0, "USD (nominal)", fm.h)
    for j, y in enumerate(range(start_year, end_year + 1)):
        ws.write_string(2, j + 1, str(y), fm.h)
    for i, (label, rng) in enumerate(lines):
        ws.write(3 + i, 0, label, fm.text)
        for j in range(end_year - start_year + 1):
            col = xl_col_to_name(j + 1)
            ws.write_formula(3 + i, j + 1, f'=SUMPRODUCT({rng},--(YEAR(M_End)=VALUE({col}$3)))', fm.money)
    r = 4 + len(lines)
    ws.write(r, 0, "DSCR (calendar year)", fm.bold)
    for j in range(end_year - start_year + 1):
        col = xl_col_to_name(j + 1)
        ws.write_formula(r, j + 1, f'=IF({col}15>0,{col}9/{col}15,"")', fm.x)
    ws.freeze_panes(3, 1)


def _write_checks(wb, fm: _Fmt, result: dict) -> None:
    ws = wb.add_worksheet("Model Checks")
    ws.set_column("B:B", 60)
    ws.set_column("C:F", 18)
    ws.write("B1", "Model checks", fm.title)
    ws.write("B2", "Internal integrity checks and cross-checks against the canonical Python engine. "
             "Python values are those calculated when this workbook was exported.", fm.sub)
    ws.write_row("B4", ["Check", "Workbook", "Python engine", "Difference", "Status"], fm.h)
    s = result["summary"]
    v = result["valuation"]
    arr = result["arrays"]

    def num(x: Any) -> Any:
        return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else x

    internal = [
        ("Sources equal uses", "=TotalSources", f"={'TotalUses'}", 1.0),
        ("Debt drawn equals debt input", "=SUM(M_Draw)", "=DebtIn", 1.0),
        ("Debt input equals lowest constraint", "=DebtIn", "=DMin", 1.0),
        ("Debt fully repaid at end", "=INDEX(M_DClose,ROWS(M_DClose))", "=0", 1.0),
        ("No principal above opening balance", "=SUMPRODUCT(--(M_Prin>M_DOpen+0.001))", "=0", 0.0),
        ("Restricted cash released at end", "=INDEX(M_RsClose,ROWS(M_RsClose))+INDEX(M_LkClose,ROWS(M_LkClose))",
         "=0", 1.0),
        ("Waterfall: CFADS - DS + reserves + cures = distributions",
         "=SUMPRODUCT(M_Ops,M_CFADS-M_DS+M_RsDraw+M_RsRel-M_RsTop-M_Trap+M_LkRel+M_Cure)", "=SUM(M_Dist)", 1.0),
    ]
    cross = [
        ("Senior debt", "=DebtIn", s["senior_debt"], 1.0, fm.money),
        ("Total uses", "=TotalUses", s["total_uses"], 1.0, fm.money),
        ("Sum of CFADS", "=SUM(M_CFADS)", float(sum(arr["cfads"])), 1.0, fm.money),
        ("Sum of distributions", "=SUM(M_Dist)", float(sum(arr["distributions"])), 1.0, fm.money),
        ("Project NPV", "=ProjNPV", s["project_npv"], 1.0, fm.money),
        ("Equity NPV", "=EqNPV", s["equity_npv"], 1.0, fm.money),
        ("Risk-adjusted NPV", "=rNPV", v["risk_adjusted_npv"], 1.0, fm.money),
        ("Project IRR", "=ProjIRR", num(s["project_irr"]), 1e-6, fm.pct),
        ("Equity IRR", "=EqIRR", num(s["equity_irr"]), 1e-6, fm.pct),
        ("Minimum annual DSCR", "=MinDSCR", num(s["min_annual_dscr"]), 1e-6, fm.x),
        ("LLCR at COD", "=LLCR0", num(s["llcr_at_cod"]), 1e-6, fm.x),
    ]
    r = 4
    first = r
    for label, wbf, pyf, tol in internal:
        ws.write(r, 1, label, fm.text)
        ws.write_formula(r, 2, wbf, fm.money)
        ws.write_formula(r, 3, pyf, fm.money)
        ws.write_formula(r, 4, f"=C{r + 1}-D{r + 1}", fm.money)
        ws.write_formula(r, 5, f'=IF(ABS(E{r + 1})<={tol},"OK","CHECK")', fm.bold)
        r += 1
    r += 1
    ws.write(r, 1, "Cross-checks: workbook vs Python engine", fm.bold)
    r += 1
    for label, wbf, pyv, tol, f in cross:
        ws.write(r, 1, label, fm.text)
        ws.write_formula(r, 2, wbf, f)
        ws.write(r, 3, pyv, f)
        ws.write_formula(r, 4, f'=IF(AND(ISNUMBER(C{r + 1}),ISNUMBER(D{r + 1})),C{r + 1}-D{r + 1},'
                               f'IF(C{r + 1}=D{r + 1},0,"mismatch"))', f)
        ws.write_formula(r, 5, f'=IF(ISNUMBER(E{r + 1}),IF(ABS(E{r + 1})<={tol},"OK","CHECK"),"CHECK")', fm.bold)
        r += 1
    r += 1
    ws.write(r, 1, "Overall", fm.bold)
    ws.write_formula(r, 5, f'=IF(COUNTIF(F{first + 1}:F{r - 1},"CHECK")=0,"ALL OK","CHECK FAILURES")', fm.bold)
    ws.conditional_format(first, 5, r, 5, {"type": "text", "criteria": "containing", "value": "CHECK",
                                            "format": fm.bad})
    ws.conditional_format(first, 5, r, 5, {"type": "text", "criteria": "containing", "value": "OK",
                                            "format": fm.ok})
    r += 2
    ws.write(r, 1, "Python engine checks at export", fm.bold)
    for c in result["checks"]:
        r += 1
        ws.write(r, 1, c["description"], fm.text)
        ws.write(r, 4, c["difference"], fm.num)
        ws.write(r, 5, "OK" if c["passed"] else "FAIL", fm.ok if c["passed"] else fm.bad)


def _write_values_table(ws, fm: _Fmt, r: int, rows: list[dict], cols: list[tuple[str, str, Any]]) -> int:
    ws.write_row(r, 1, [h for _, h, _ in cols], fm.h)
    for row in rows:
        r += 1
        for j, (k, _, f) in enumerate(cols):
            val = row.get(k)
            ws.write(r, 1 + j, "n/a" if val is None else val, f)
    return r + 2


def build_workbook(a: FinancialAssumptions, project: dict, model_version: int, model_label: str) -> bytes:
    result = run_model(a)
    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"in_memory": True})
    wb.set_calc_mode("auto")
    wb.set_properties({"title": f"GridGate model - {project['name']}", "author": "GridGate",
                       "comments": "Generated by GridGate (Apache-2.0)."})
    fm = _Fmt(wb)
    synthetic = project.get("data_label") if project.get("is_synthetic") else None
    now = datetime.now(UTC)
    n = len(result["arrays"]["period"])

    # Cover
    ws = wb.add_worksheet("Cover")
    ws.set_column("B:B", 34)
    ws.set_column("C:C", 70)
    ws.write("B2", "GridGate", fm.title)
    ws.write("B3", "BESS Development Risk & Capital Allocation Platform", fm.sub)
    if synthetic:
        ws.write("B5", synthetic, fm.warn)
    meta = [("Project", project["name"]), ("Project code", project["code"]),
            ("Model version", f"v{model_version} - {model_label}"), ("Engine version", ENGINE_VERSION),
            ("Exported (UTC)", now.strftime("%Y-%m-%d %H:%M")), ("Scenario", "As saved in this model version"),
            ("Currency", a.currency), ("Convention", "Nominal; " + result["summary"]["return_basis"]),
            ("Valuation date", a.schedule.valuation_date.isoformat()),
            ("Source dataset vintage", "No external dataset used by this model version"
             if not any(p.data_status.value == "VERIFIED_SOURCE" for p in a.provenance.values())
             else "NLR 2025 ATB methodology values (see Data Sources)"),
            ("Disclaimer", "Model estimate from stated assumptions. Not investment, tax or legal advice; "
                           "not an appraisal; does not predict interconnection approval.")]
    for i, (k, v) in enumerate(meta):
        ws.write(6 + i, 1, k, fm.bold)
        ws.write(6 + i, 2, v, fm.wrap)

    # Instructions
    ws = wb.add_worksheet("Instructions")
    ws.set_column("B:B", 120)
    lines = [
        ("How to use this workbook", fm.title),
        ("1. Inputs live on 'Assumptions' (blue text, yellow fill). Change them and the model recalculates.", fm.text),
        ("2. 'Monthly Model' holds every schedule as formulas, grouped left to right: timeline, development & "
         "construction, revenue, operating costs, CFADS (incl. optional tax), debt sizing, debt schedule, cash "
         "waterfall (DSRA and lock-up), returns.", fm.text),
        ("3. 'Debt Sizing' derives DSCR, LLCR, LTC and cap constraints and sources & uses. 'Returns & Valuation' "
         "computes XIRR/XNPV, credit ratios and the development-stage valuation.", fm.text),
        ("4. Bold navy cells on grey are engine inputs. The senior debt amount and construction equity are "
         "solved by the "
         "GridGate Python engine because interest during construction and loan-to-cost depend on the debt itself. "
         "If you change inputs, 'Model Checks' shows whether the debt input still equals the lowest constraint; "
         "re-export from GridGate (or adjust the bold navy engine cells) when it does not.", fm.text),
        ("5. The timeline length is fixed at export. Changing development, construction or life months here "
         "shifts flags within the existing rows but cannot add rows; re-export for timing changes.", fm.text),
        ("6. 'Scenarios & Sensitivities' are Python engine outputs (each case is a full model run) and are "
         "values, not formulas.", fm.text),
        ("Colour convention: blue = hard-coded input; black = formula; green = link to another sheet; "
         "bold navy on grey = engine-solved input; red = warning.", fm.text),
        ("Conventions: monthly interest = annual nominal rate / 12 on opening balance; cash flows at period end; "
         "XIRR/XNPV Actual/365 re-based to the valuation date; equity-first construction funding; IDC funded from "
         "draws; sculpted debt service = max(CFADS,0)/target DSCR scaled to the binding constraint.", fm.text),
        ("Tax (if enabled) is computed on an unlevered basis (interest not deducted) with straight-line "
         "depreciation and NOL carry-forward. No tax credits are applied. This is not tax advice.", fm.text),
        ("Recalculation: this file is generated without cached values in some viewers. Open in Excel or "
         "LibreOffice Calc to calculate. GridGate's test suite recalculates it with LibreOffice and compares "
         "results to the Python engine.", fm.text),
    ]
    for i, (t, f) in enumerate(lines):
        ws.write(1 + i * 2, 1, t, f)

    # Executive summary (links)
    ws = wb.add_worksheet("Executive Summary")
    ws.set_column("B:B", 46)
    ws.set_column("C:C", 20)
    ws.write("B1", "Executive summary", fm.title)
    if synthetic:
        ws.write("B2", synthetic, fm.warn)
    ex = [("Power (MW)", "=PowerMW", fm.link_x), ("Energy (MWh)", "=EnergyMWh", fm.link_x),
          ("COD (period start)", "=EDATE(ValDate,CODIdx)", fm.link_date),
          ("Total uses (USD)", "=TotalUses", fm.link_money), ("Senior debt (USD)", "=DebtIn", fm.link_money),
          ("Gearing (debt / uses)", "=IF(TotalUses>0,DebtIn/TotalUses,0)", fm.link_pct),
          ("Minimum annual DSCR", "=MinDSCR", fm.link_x), ("LLCR at COD", "=LLCR0", fm.link_x),
          ("Project IRR", "=ProjIRR", fm.link_pct), ("Project NPV", "=ProjNPV", fm.link_money),
          ("Equity IRR", "=EqIRR", fm.link_pct), ("Equity NPV", "=EqNPV", fm.link_money),
          ("Equity MOIC", "=EqMOIC", fm.link_x), ("Probability of COD (input)", "=PCOD", fm.link_pct),
          ("Risk-adjusted NPV", "=rNPV", fm.link_money),
          ("Max acquisition price at hurdle", "=MaxPrice", fm.link_money),
          ("Capital loss if withdrawn", "=LossIfWd", fm.link_money)]
    link_num = wb.add_format({"font_name": FONT, "font_size": 9, "font_color": "#008000",
                              "num_format": "#,##0.0"})
    for i, (label, f, ff) in enumerate(ex):
        ws.write(3 + i, 1, label, fm.text)
        ws.write_formula(3 + i, 2, f, link_num if label.startswith(("Power", "Energy")) else ff)

    _write_assumptions(wb, fm, a, result)

    # Data sources
    ws = wb.add_worksheet("Data Sources")
    ws.set_column("B:B", 36)
    ws.set_column("C:G", 30)
    ws.write("B1", "Data sources and provenance", fm.title)
    ws.write_row("B3", ["Assumption", "Evidence class", "Source", "Reference", "Notes"], fm.h)
    for i, (k, p) in enumerate(sorted(a.provenance.items())):
        ws.write_row(3 + i, 1, [k, p.data_status.value, p.source, p.reference or "", p.notes or ""], fm.text)
    r = 5 + len(a.provenance)
    ws.write(r, 1, "Inputs without a provenance entry are treated as USER_INPUT.", fm.sub)
    if synthetic:
        ws.write(r + 1, 1, "This project is synthetic demonstration data. No value is a market benchmark.", fm.warn)

    _write_monthly(wb, fm, n, synthetic)
    _write_debt_sizing(wb, fm, result)
    _write_returns(wb, fm)
    start_year = a.schedule.valuation_date.year
    end_year = result["arrays"]["period_end"][-1].year
    _write_annual(wb, fm, start_year, end_year)

    # Scenarios (values)
    ws = wb.add_worksheet("Scenarios & Sensitivities")
    ws.set_column("B:L", 16)
    ws.write("B1", "Scenarios and sensitivities (Python engine outputs - values, not formulas)", fm.title)
    ws.write("B2", "Case adjustments are illustrative defaults; see GridGate API /scenarios for definitions.", fm.sub)
    cols = [("case", "Case", fm.text), ("cod_date", "COD", fm.text), ("senior_debt", "Senior debt", fm.money),
            ("min_annual_dscr", "Min DSCR", fm.x), ("project_irr", "Project IRR", fm.pct),
            ("project_npv", "Project NPV", fm.money), ("equity_irr", "Equity IRR", fm.pct),
            ("equity_npv", "Equity NPV", fm.money), ("risk_adjusted_npv", "Risk-adj. NPV", fm.money)]
    r = _write_values_table(ws, fm, 3, run_cases(a), cols)
    ws.write(r, 1, "Development delay sensitivity", fm.bold)
    _write_values_table(ws, fm, r + 1, delay_sensitivity(a),
                        cols + [("additional_development_spend", "Extra dev spend", fm.money)])

    # Planned modules: clearly labelled, no placeholder numbers
    for name, text in (("Monte Carlo", "Monte Carlo simulation is planned for Phase 6 and not implemented in "
                        "this version. No simulated results are shown."),
                       ("Portfolio Allocation", "Portfolio optimisation is planned for Phase 6 and not "
                        "implemented in this version. No allocation results are shown.")):
        ws = wb.add_worksheet(name)
        ws.set_column("B:B", 100)
        ws.write("B1", name, fm.title)
        ws.write("B3", text, fm.warn)

    _write_checks(wb, fm, result)
    wb.get_worksheet_by_name("Cover").activate()
    wb.close()
    return buf.getvalue()
