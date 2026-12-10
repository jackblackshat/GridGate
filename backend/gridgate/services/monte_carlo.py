"""Monte Carlo simulation engine for financial uncertainty analysis.

Provides simulation capabilities for single projects and portfolios,
modeling uncertainty in capex, revenue, opex, and completion probability.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from sqlalchemy.orm import Session

from ..db import Project, ModelVersion
from ..finance.assumptions import FinancialAssumptions
from ..finance.engine import run_model


@dataclass
class SimulationConfig:
    """Configuration for Monte Carlo simulation."""

    n_simulations: int = 1000
    seed: int | None = None

    # Variable distributions (as standard deviation percentage of base)
    capex_std_pct: float = 0.10  # 10% std dev
    revenue_std_pct: float = 0.15  # 15% std dev
    opex_std_pct: float = 0.05  # 5% std dev
    completion_prob: float = 0.70  # Base probability of reaching COD

    # Correlation assumptions
    capex_revenue_corr: float = 0.0  # Usually independent
    market_factor_std: float = 0.10  # Shared market factor volatility


@dataclass
class SimulationResult:
    """Result of Monte Carlo simulation."""

    irr_distribution: list[float]
    npv_distribution: list[float]
    percentiles: dict[str, dict[str, float]]  # {"5": {irr: x, npv: y}, "50": ..., "95": ...}
    probability_of_loss: float  # P(NPV < 0)
    expected_irr: float
    expected_npv: float
    value_at_risk_95: float  # 5th percentile NPV
    conditional_var_95: float  # Average of worst 5% outcomes
    n_simulations: int
    n_failed: int  # Simulations that didn't reach COD

    def to_dict(self) -> dict[str, Any]:
        return {
            "irr_distribution": self.irr_distribution,
            "npv_distribution": self.npv_distribution,
            "percentiles": self.percentiles,
            "probability_of_loss": self.probability_of_loss,
            "expected_irr": self.expected_irr,
            "expected_npv": self.expected_npv,
            "value_at_risk_95": self.value_at_risk_95,
            "conditional_var_95": self.conditional_var_95,
            "n_simulations": self.n_simulations,
            "n_failed": self.n_failed,
        }


def monte_carlo_project(
    assumptions: FinancialAssumptions,
    config: SimulationConfig | None = None,
) -> SimulationResult:
    """Run Monte Carlo simulation for a single project.

    Varies key assumptions according to configured distributions
    and aggregates results.

    Args:
        assumptions: Base financial assumptions
        config: Simulation configuration

    Returns:
        SimulationResult with distribution statistics
    """
    config = config or SimulationConfig()

    if config.seed is not None:
        np.random.seed(config.seed)

    irr_results = []
    npv_results = []
    n_failed = 0

    base_dict = assumptions.model_dump()

    for _ in range(config.n_simulations):
        # Determine if project reaches COD
        if np.random.random() > config.completion_prob:
            # Project fails - record as failure (NPV = -spent capital)
            n_failed += 1
            spent = (
                base_dict.get("development", {}).get("spend_to_date", 0)
                + base_dict.get("construction", {}).get("capex_per_kw", 0)
                * base_dict.get("technical", {}).get("power_mw", 0)
                * 1000
                * 0.1  # Assume 10% spent before failure
            )
            npv_results.append(-spent)
            irr_results.append(float("nan"))
            continue

        # Apply random variations to assumptions
        varied = _apply_variations(base_dict, config)

        try:
            # Run financial model with varied assumptions
            varied_assumptions = FinancialAssumptions.model_validate(varied)
            result = run_model(varied_assumptions)

            # Extract results
            summary = result.get("summary", {})
            irr = summary.get("project_irr")
            npv = summary.get("project_npv")

            if irr is not None and not np.isnan(irr):
                irr_results.append(irr)
            else:
                irr_results.append(float("nan"))

            if npv is not None and not np.isnan(npv):
                npv_results.append(npv)
            else:
                npv_results.append(0.0)

        except Exception:
            # Model failed - treat as moderate loss
            n_failed += 1
            npv_results.append(-1_000_000)
            irr_results.append(float("nan"))

    # Calculate statistics
    valid_irrs = [x for x in irr_results if not np.isnan(x)]
    valid_npvs = [x for x in npv_results if not np.isnan(x)]

    if not valid_npvs:
        return SimulationResult(
            irr_distribution=[],
            npv_distribution=[],
            percentiles={},
            probability_of_loss=1.0,
            expected_irr=float("nan"),
            expected_npv=0.0,
            value_at_risk_95=0.0,
            conditional_var_95=0.0,
            n_simulations=config.n_simulations,
            n_failed=n_failed,
        )

    # Calculate percentiles
    percentile_keys = [5, 10, 25, 50, 75, 90, 95]
    percentiles = {}
    for p in percentile_keys:
        percentiles[str(p)] = {
            "irr": float(np.nanpercentile(irr_results, p)) if valid_irrs else None,
            "npv": float(np.percentile(valid_npvs, p)),
        }

    # VaR and CVaR
    npv_array = np.array(valid_npvs)
    var_95 = float(np.percentile(npv_array, 5))
    worst_5_pct = npv_array[npv_array <= var_95]
    cvar_95 = float(np.mean(worst_5_pct)) if len(worst_5_pct) > 0 else var_95

    return SimulationResult(
        irr_distribution=valid_irrs[:100],  # Limit for JSON size
        npv_distribution=valid_npvs[:100],
        percentiles=percentiles,
        probability_of_loss=sum(1 for x in valid_npvs if x < 0) / len(valid_npvs),
        expected_irr=float(np.nanmean(irr_results)) if valid_irrs else float("nan"),
        expected_npv=float(np.mean(valid_npvs)),
        value_at_risk_95=var_95,
        conditional_var_95=cvar_95,
        n_simulations=config.n_simulations,
        n_failed=n_failed,
    )


def _apply_variations(base: dict, config: SimulationConfig) -> dict:
    """Apply random variations to assumptions dict."""
    varied = _deep_copy(base)

    # Vary capex
    if "construction" in varied:
        capex = varied["construction"].get("capex_per_kw", 0)
        if capex > 0:
            varied["construction"]["capex_per_kw"] = capex * (
                1 + np.random.normal(0, config.capex_std_pct)
            )

    # Vary revenue (merchant prices or tolling rate)
    if "merchant" in varied:
        for key in ["energy_price_kwh", "capacity_price_kw_month", "ancillary_price_mwh"]:
            if key in varied["merchant"]:
                val = varied["merchant"][key]
                if val and val > 0:
                    varied["merchant"][key] = val * (
                        1 + np.random.normal(0, config.revenue_std_pct)
                    )

    if "tolling" in varied:
        for key in ["fixed_payment_kw_month", "variable_payment_mwh"]:
            if key in varied["tolling"]:
                val = varied["tolling"][key]
                if val and val > 0:
                    varied["tolling"][key] = val * (
                        1 + np.random.normal(0, config.revenue_std_pct)
                    )

    # Vary opex
    if "operations" in varied:
        for key in ["fixed_om_kw_year", "variable_om_mwh"]:
            if key in varied["operations"]:
                val = varied["operations"][key]
                if val and val > 0:
                    varied["operations"][key] = val * (
                        1 + np.random.normal(0, config.opex_std_pct)
                    )

    return varied


def _deep_copy(d: dict) -> dict:
    """Deep copy a dict (simple version for JSON-like structures)."""
    result = {}
    for k, v in d.items():
        if isinstance(v, dict):
            result[k] = _deep_copy(v)
        elif isinstance(v, list):
            result[k] = [_deep_copy(x) if isinstance(x, dict) else x for x in v]
        else:
            result[k] = v
    return result


def monte_carlo_portfolio(
    projects_assumptions: list[tuple[Project, FinancialAssumptions]],
    allocations: dict[int, float],  # project_id -> capital allocation
    config: SimulationConfig | None = None,
    correlation: float = 0.3,  # Correlation between project returns
) -> SimulationResult:
    """Portfolio-level Monte Carlo simulation with correlations.

    Simulates entire portfolio, accounting for correlation between projects
    due to shared market factors.

    Args:
        projects_assumptions: List of (Project, Assumptions) tuples
        allocations: Capital allocation per project (by project_id)
        config: Simulation configuration
        correlation: Return correlation between projects

    Returns:
        SimulationResult for portfolio
    """
    config = config or SimulationConfig()

    if config.seed is not None:
        np.random.seed(config.seed)

    n_projects = len(projects_assumptions)
    if n_projects == 0:
        return SimulationResult(
            irr_distribution=[],
            npv_distribution=[],
            percentiles={},
            probability_of_loss=0.0,
            expected_irr=0.0,
            expected_npv=0.0,
            value_at_risk_95=0.0,
            conditional_var_95=0.0,
            n_simulations=0,
            n_failed=0,
        )

    portfolio_npvs = []
    n_failed = 0

    # Generate correlated random factors
    # Using Cholesky decomposition for correlation
    cov_matrix = np.full((n_projects, n_projects), correlation)
    np.fill_diagonal(cov_matrix, 1.0)

    try:
        cholesky = np.linalg.cholesky(cov_matrix)
    except np.linalg.LinAlgError:
        # Fallback to independent if correlation matrix is not valid
        cholesky = np.eye(n_projects)

    for sim in range(config.n_simulations):
        # Generate correlated random factors for this simulation
        independent = np.random.normal(0, 1, n_projects)
        correlated = cholesky @ independent

        portfolio_npv = 0.0
        sim_failed = False

        for i, (project, assumptions) in enumerate(projects_assumptions):
            project_id = project.id
            allocation = allocations.get(project_id, 0)

            if allocation <= 0:
                continue

            # Check if project reaches COD (using correlated factor)
            # Higher correlated factor = more likely to succeed
            completion_threshold = config.completion_prob + correlated[i] * 0.1
            if np.random.random() > min(0.95, max(0.05, completion_threshold)):
                # Project fails
                portfolio_npv -= allocation * 0.5  # Lose 50% of allocation
                sim_failed = True
                continue

            # Run model with variations scaled by allocation weight
            base_dict = assumptions.model_dump()
            varied_config = SimulationConfig(
                n_simulations=1,
                capex_std_pct=config.capex_std_pct * (1 + correlated[i] * 0.2),
                revenue_std_pct=config.revenue_std_pct * (1 + correlated[i] * 0.2),
                opex_std_pct=config.opex_std_pct,
            )
            varied = _apply_variations(base_dict, varied_config)

            try:
                varied_assumptions = FinancialAssumptions.model_validate(varied)
                result = run_model(varied_assumptions)
                summary = result.get("summary", {})
                npv = summary.get("project_npv", 0)

                # Scale NPV by allocation weight
                total_capital = sum(allocations.values())
                weight = allocation / total_capital if total_capital > 0 else 0
                portfolio_npv += npv * weight

            except Exception:
                portfolio_npv -= allocation * 0.3
                sim_failed = True

        portfolio_npvs.append(portfolio_npv)
        if sim_failed:
            n_failed += 1

    # Calculate portfolio statistics
    npv_array = np.array(portfolio_npvs)

    percentile_keys = [5, 10, 25, 50, 75, 90, 95]
    percentiles = {}
    for p in percentile_keys:
        percentiles[str(p)] = {
            "irr": None,  # Portfolio IRR is complex to calculate
            "npv": float(np.percentile(npv_array, p)),
        }

    var_95 = float(np.percentile(npv_array, 5))
    worst_5_pct = npv_array[npv_array <= var_95]
    cvar_95 = float(np.mean(worst_5_pct)) if len(worst_5_pct) > 0 else var_95

    return SimulationResult(
        irr_distribution=[],  # Not calculated for portfolio
        npv_distribution=portfolio_npvs[:100],
        percentiles=percentiles,
        probability_of_loss=float(np.mean(npv_array < 0)),
        expected_irr=float("nan"),
        expected_npv=float(np.mean(npv_array)),
        value_at_risk_95=var_95,
        conditional_var_95=cvar_95,
        n_simulations=config.n_simulations,
        n_failed=n_failed,
    )


def scenario_analysis(
    assumptions: FinancialAssumptions,
    scenarios: dict[str, dict[str, float]],
) -> dict[str, dict[str, Any]]:
    """Run deterministic scenario analysis.

    Args:
        assumptions: Base assumptions
        scenarios: Dict of scenario name -> parameter adjustments
            e.g., {"downside": {"capex": 1.2, "revenue": 0.8}}

    Returns:
        Dict of scenario name -> results
    """
    results = {}
    base_dict = assumptions.model_dump()

    for scenario_name, adjustments in scenarios.items():
        varied = _deep_copy(base_dict)

        # Apply adjustments
        if "capex" in adjustments:
            if "construction" in varied:
                varied["construction"]["capex_per_kw"] *= adjustments["capex"]

        if "revenue" in adjustments:
            if "merchant" in varied:
                for key in ["energy_price_kwh", "capacity_price_kw_month"]:
                    if key in varied["merchant"] and varied["merchant"][key]:
                        varied["merchant"][key] *= adjustments["revenue"]
            if "tolling" in varied:
                for key in ["fixed_payment_kw_month", "variable_payment_mwh"]:
                    if key in varied["tolling"] and varied["tolling"][key]:
                        varied["tolling"][key] *= adjustments["revenue"]

        if "opex" in adjustments:
            if "operations" in varied:
                for key in ["fixed_om_kw_year", "variable_om_mwh"]:
                    if key in varied["operations"] and varied["operations"][key]:
                        varied["operations"][key] *= adjustments["opex"]

        try:
            varied_assumptions = FinancialAssumptions.model_validate(varied)
            result = run_model(varied_assumptions)
            results[scenario_name] = {
                "summary": to_jsonable(result.get("summary", {})),
                "adjustments": adjustments,
            }
        except Exception as e:
            results[scenario_name] = {
                "error": str(e),
                "adjustments": adjustments,
            }

    return results
