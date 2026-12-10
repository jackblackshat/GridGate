"""Financial model assumptions with provenance.

Conventions (also documented in docs/METHODOLOGY.md):

* All currency amounts are nominal USD unless a field says otherwise.
* Capex, merchant revenue and operating-cost inputs are stated in
  valuation-date dollars and escalated monthly from the valuation date at their
  own escalation rates: factor(t) = (1 + rate) ** (t / 12), t = months since
  the valuation date.
* Tolling prices are stated at COD and escalate in annual steps per contract
  year, as tolling agreements usually do.
* Merchant revenue is *net of charging cost* (it is the output of a dispatch
  model or market forecast). The model does not dispatch the battery.
* Returns are pre-tax unless ``tax.enabled`` is true.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator, model_validator


class EvidenceClass(StrEnum):
    VERIFIED_SOURCE = "VERIFIED_SOURCE"
    USER_INPUT = "USER_INPUT"
    MODEL_ESTIMATE = "MODEL_ESTIMATE"
    ILLUSTRATIVE_ASSUMPTION = "ILLUSTRATIVE_ASSUMPTION"
    UNVERIFIED = "UNVERIFIED"
    STALE_SOURCE = "STALE_SOURCE"
    SYNTHETIC_DEMO = "SYNTHETIC_DEMO"


class Provenance(BaseModel):
    source: str
    data_status: EvidenceClass
    publication_year: int | None = None
    reference: str | None = None
    retrieved_at: str | None = None
    notes: str | None = None


class AugmentationMode(StrEnum):
    # Fixed O&M already pays for augmentation that keeps the plant at rated
    # capacity (the NLR 2025 ATB methodology). No degradation, no separate capex.
    INCLUDED_IN_FIXED_OM = "included_in_fixed_om"
    # Capacity degrades; periodic augmentation capex restores it.
    EXPLICIT_CAPEX = "explicit_capex"
    # Capacity degrades and is never restored.
    NONE = "none"


class Amortization(StrEnum):
    SCULPTED = "sculpted"
    LEVEL = "level"


class Technical(BaseModel):
    power_mw: float = Field(gt=0)
    energy_mwh: float = Field(gt=0)
    round_trip_efficiency: float = Field(0.85, gt=0, le=1)
    availability: float = Field(0.97, gt=0, le=1)
    cycles_per_year: float = Field(365, ge=0)
    degradation_per_year: float = Field(0.02, ge=0, lt=1)
    augmentation_mode: AugmentationMode = AugmentationMode.INCLUDED_IN_FIXED_OM
    augmentation_interval_years: int = Field(5, ge=1)
    augmentation_cost_per_kwh: float = Field(0.0, ge=0)

    @property
    def duration_hours(self) -> float:
        return self.energy_mwh / self.power_mw


class Schedule(BaseModel):
    valuation_date: date
    development_months_remaining: int = Field(ge=0, le=240)
    development_delay_months: int = Field(0, ge=0, le=120)
    construction_months: int = Field(ge=0, le=60)
    operating_life_years: int = Field(ge=1, le=40)

    @field_validator("valuation_date")
    @classmethod
    def first_of_month(cls, v: date) -> date:
        if v.day != 1:
            raise ValueError("valuation_date must be the first day of a month")
        return v


class DevelopmentCosts(BaseModel):
    spend_to_date: float = Field(0.0, ge=0, description="Sunk development spend (USD)")
    remaining_spend: float = Field(0.0, ge=0, description="Future development spend to NTP (USD)")
    recoverable_deposits: float = Field(
        0.0, ge=0, description="Deposits refundable if the project withdraws (USD)"
    )
    carry_cost_per_delay_month: float = Field(
        0.0, ge=0, description="Extra development spend per month of delay (USD)"
    )


class ConstructionCosts(BaseModel):
    epc_price: float = Field(ge=0, description="EPC contract price, valuation-date USD")
    interconnection_upgrades: float = Field(0.0, ge=0)
    owner_costs: float = Field(0.0, ge=0)
    contingency_pct_of_epc: float = Field(0.05, ge=0, le=1)
    escalation_rate: float = Field(0.0, ge=-0.2, le=0.5)
    overrun_pct: float = Field(0.0, ge=-0.5, le=2.0, description="Scenario overrun on hard costs")

    @property
    def hard_cost_base(self) -> float:
        return (
            self.epc_price * (1 + self.contingency_pct_of_epc)
            + self.interconnection_upgrades
            + self.owner_costs
        )


class Revenue(BaseModel):
    contracted_share: float = Field(0.0, ge=0, le=1)
    toll_price_per_kw_month: float = Field(0.0, ge=0, description="USD/kW-month at COD")
    toll_escalation: float = Field(0.0, ge=-0.1, le=0.2)
    contract_tenor_years: int = Field(0, ge=0, le=40)
    guaranteed_availability: float = Field(0.95, gt=0, le=1)
    merchant_revenue_per_kw_year: float = Field(
        0.0, ge=0, description="Net merchant + ancillary revenue, valuation-date USD/kW-yr"
    )
    merchant_escalation: float = Field(0.0, ge=-0.2, le=0.2)
    merchant_haircut: float = Field(0.0, ge=0, le=1)
    merchant_curve_per_kw_year: list[float] | None = Field(
        None, description="Optional nominal USD/kW-yr by operating year; overrides flat + escalation"
    )


class OperatingCosts(BaseModel):
    fixed_om_per_kw_year: float = Field(ge=0)
    variable_om_per_mwh: float = Field(0.0, ge=0)
    insurance_pct_of_capex: float = Field(0.0, ge=0, le=0.1)
    property_tax_pct_of_capex: float = Field(0.0, ge=0, le=0.1)
    land_lease_per_year: float = Field(0.0, ge=0)
    other_fixed_per_year: float = Field(0.0, ge=0)
    escalation_rate: float = Field(0.025, ge=-0.1, le=0.2)


class Tax(BaseModel):
    enabled: bool = False
    rate: float = Field(0.21, ge=0, le=0.6)
    depreciation_years: int = Field(15, ge=1, le=40)


class Financing(BaseModel):
    debt_enabled: bool = True
    interest_rate: float = Field(0.07, ge=0, le=0.3, description="Annual nominal, monthly compounding")
    upfront_fee_pct: float = Field(0.02, ge=0, le=0.1)
    tenor_years: int = Field(12, ge=1, le=35)
    amortization: Amortization = Amortization.SCULPTED
    target_dscr: float = Field(1.35, gt=1.0, le=5)
    min_llcr: float = Field(1.35, gt=1.0, le=5)
    max_ltc: float = Field(0.7, ge=0, le=0.95)
    max_debt_amount: float | None = Field(None, ge=0)
    dsra_months: int = Field(6, ge=0, le=24)
    lockup_dscr: float = Field(1.10, ge=0, le=5)


class Valuation(BaseModel):
    project_discount_rate: float = Field(0.08, gt=-0.5, lt=1)
    equity_discount_rate: float = Field(0.10, gt=-0.5, lt=1)
    acquisition_hurdle_rate: float = Field(0.12, gt=-0.5, lt=1)
    terminal_value: float = Field(0.0, description="Nominal USD at end of life (negative = net decommissioning)")
    probability_of_cod: float = Field(1.0, ge=0, le=1)
    failure_spend_fraction: float = Field(
        0.5, ge=0, le=1, description="Share of remaining dev spend incurred before a withdrawal"
    )


class FinancialAssumptions(BaseModel):
    currency: str = "USD"
    convention: str = "nominal"
    technical: Technical
    schedule: Schedule
    development: DevelopmentCosts
    construction: ConstructionCosts
    revenue: Revenue
    opex: OperatingCosts
    tax: Tax = Tax()
    financing: Financing = Financing()
    valuation: Valuation = Valuation()
    provenance: dict[str, Provenance] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_consistency(self) -> FinancialAssumptions:
        if self.financing.debt_enabled and self.financing.tenor_years > self.schedule.operating_life_years:
            raise ValueError("Debt tenor cannot exceed the operating life")
        if self.financing.debt_enabled and self.schedule.construction_months == 0:
            raise ValueError("Debt is drawn during construction; an operating asset (0 construction "
                             "months) must be modelled unlevered in this version")
        if self.revenue.contracted_share > 0 and self.revenue.contract_tenor_years == 0:
            raise ValueError("A contracted share requires a contract tenor")
        if self.development.recoverable_deposits > (
            self.development.spend_to_date + self.development.remaining_spend
        ):
            raise ValueError("Recoverable deposits cannot exceed total development spend")
        return self


def atb_2025_benchmark_provenance() -> dict[str, Provenance]:
    """Provenance entries for values taken from the NLR 2025 ATB methodology page.

    Only methodology values stated in the page text are tagged VERIFIED_SOURCE.
    The ATB's cost figures are not reproduced here; capex stays user-entered.
    """
    ref = "https://atb.nlr.gov/electricity/2025/utility-scale_battery_storage"
    base = dict(source="NLR 2025 Annual Technology Baseline", publication_year=2025, reference=ref)
    return {
        "technical.round_trip_efficiency": Provenance(
            data_status=EvidenceClass.VERIFIED_SOURCE,
            notes="ATB benchmark of 85%. A national benchmark, not a supplier guarantee.",
            **base,
        ),
        "technical.cycles_per_year": Provenance(
            data_status=EvidenceClass.VERIFIED_SOURCE,
            notes="ATB assumes approximately one cycle per day.",
            **base,
        ),
        "technical.augmentation_mode": Provenance(
            data_status=EvidenceClass.VERIFIED_SOURCE,
            notes="ATB fixed O&M includes augmentation to hold rated capacity over 15 years; "
            "do not add separate augmentation capex in this mode.",
            **base,
        ),
        "opex.fixed_om_per_kw_year": Provenance(
            data_status=EvidenceClass.MODEL_ESTIMATE,
            notes="Derived as 4% of capital cost in $/kW per the ATB FOM methodology.",
            **base,
        ),
        "opex.variable_om_per_mwh": Provenance(
            data_status=EvidenceClass.VERIFIED_SOURCE,
            notes="ATB assumes no variable O&M.",
            **base,
        ),
    }
