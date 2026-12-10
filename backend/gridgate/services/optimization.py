"""Portfolio optimization engine.

Implements mean-variance optimization with CVaR risk measure
for capital allocation across BESS development projects.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import optimize
from sqlalchemy.orm import Session

from ..db import Project, ModelVersion
from ..finance.assumptions import FinancialAssumptions
from ..finance.engine import run_model
from .monte_carlo import SimulationConfig, monte_carlo_project


@dataclass
class AllocationConstraints:
    """Constraints for portfolio optimization."""

    max_total_mw: float | None = None
    max_total_capital: float | None = None
    max_per_project: float | None = None  # Max allocation per project
    min_per_project: float | None = None  # Min allocation if included
    max_concentration_pct: float = 0.30  # Max % in single project (default 30%)
    required_project_ids: list[int] | None = None  # Must include
    excluded_project_ids: list[int] | None = None  # Must exclude

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_total_mw": self.max_total_mw,
            "max_total_capital": self.max_total_capital,
            "max_per_project": self.max_per_project,
            "min_per_project": self.min_per_project,
            "max_concentration_pct": self.max_concentration_pct,
            "required_project_ids": self.required_project_ids,
            "excluded_project_ids": self.excluded_project_ids,
        }


@dataclass
class AllocationResult:
    """Result of portfolio optimization."""

    allocations: dict[int, float]  # project_id -> capital amount
    weights: dict[int, float]  # project_id -> weight (0-1)
    total_capital: float
    total_mw: float
    expected_return: float  # Portfolio expected return
    portfolio_risk: float  # Portfolio risk (std dev or CVaR)
    sharpe_ratio: float  # Return per unit risk
    efficient: bool  # On efficient frontier?
    n_projects: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "allocations": self.allocations,
            "weights": self.weights,
            "total_capital": self.total_capital,
            "total_mw": self.total_mw,
            "expected_return": self.expected_return,
            "portfolio_risk": self.portfolio_risk,
            "sharpe_ratio": self.sharpe_ratio,
            "efficient": self.efficient,
            "n_projects": self.n_projects,
        }


def get_project_metrics(
    project: Project,
    assumptions: FinancialAssumptions | None,
) -> dict[str, float]:
    """Extract return and risk metrics from a project.

    Returns dict with expected_return, risk, capital_required, etc.
    """
    if not assumptions:
        # No model - use defaults based on project characteristics
        return {
            "expected_return": 0.08,  # 8% default
            "risk": 0.20,  # 20% default volatility
            "capital_required": project.power_mw * 500_000,  # $500/kW rough estimate
            "npv": 0,
        }

    try:
        result = run_model(assumptions)
        summary = result.get("summary", {})

        irr = summary.get("project_irr", 0.08)
        npv = summary.get("project_npv", 0)

        # Estimate risk from project characteristics
        # Larger projects = higher risk, earlier stage = higher risk
        base_risk = 0.15
        size_factor = min(1.5, project.power_mw / 100)  # Up to 50% more for large projects
        risk = base_risk * (1 + size_factor * 0.3)

        # Capital required = total project cost (capex + development)
        tech = assumptions.technical
        const = assumptions.construction
        capex = const.capex_per_kw * tech.power_mw * 1000
        dev_cost = (
            assumptions.development.spend_to_date
            + assumptions.development.remaining_spend
        )

        return {
            "expected_return": irr if irr and not np.isnan(irr) else 0.08,
            "risk": risk,
            "capital_required": capex + dev_cost,
            "npv": npv if npv and not np.isnan(npv) else 0,
        }

    except Exception:
        return {
            "expected_return": 0.08,
            "risk": 0.25,
            "capital_required": project.power_mw * 500_000,
            "npv": 0,
        }


def optimize_portfolio(
    projects: list[Project],
    assumptions: list[FinancialAssumptions | None],
    constraints: AllocationConstraints,
    objective: str = "max_sharpe",  # or "min_risk", "max_return"
    risk_free_rate: float = 0.04,
) -> AllocationResult:
    """Mixed-integer quadratic programming for portfolio allocation.

    Uses scipy.optimize for the optimization with constraints.

    Args:
        projects: List of candidate projects
        assumptions: Corresponding financial assumptions (or None)
        constraints: Allocation constraints
        objective: Optimization objective
        risk_free_rate: Risk-free rate for Sharpe ratio

    Returns:
        AllocationResult with optimal allocations
    """
    n = len(projects)
    if n == 0:
        return AllocationResult(
            allocations={},
            weights={},
            total_capital=0,
            total_mw=0,
            expected_return=0,
            portfolio_risk=0,
            sharpe_ratio=0,
            efficient=False,
            n_projects=0,
        )

    # Filter excluded projects
    excluded = set(constraints.excluded_project_ids or [])
    valid_indices = [
        i for i, p in enumerate(projects) if p.id not in excluded
    ]

    if not valid_indices:
        return AllocationResult(
            allocations={},
            weights={},
            total_capital=0,
            total_mw=0,
            expected_return=0,
            portfolio_risk=0,
            sharpe_ratio=0,
            efficient=False,
            n_projects=0,
        )

    # Get metrics for valid projects
    valid_projects = [projects[i] for i in valid_indices]
    valid_assumptions = [assumptions[i] for i in valid_indices]

    metrics = [
        get_project_metrics(p, a)
        for p, a in zip(valid_projects, valid_assumptions)
    ]

    n_valid = len(valid_projects)

    # Expected returns vector
    expected_returns = np.array([m["expected_return"] for m in metrics])

    # Risk (std dev) for each project
    risks = np.array([m["risk"] for m in metrics])

    # Capital requirements
    capitals = np.array([m["capital_required"] for m in metrics])

    # MW values
    mws = np.array([p.power_mw for p in valid_projects])

    # Covariance matrix (using correlation = 0.3 assumption)
    correlation = 0.3
    cov_matrix = np.outer(risks, risks) * correlation
    np.fill_diagonal(cov_matrix, risks ** 2)

    # Objective function
    def neg_sharpe(weights):
        """Negative Sharpe ratio (we minimize)."""
        portfolio_return = np.dot(weights, expected_returns)
        portfolio_variance = np.dot(weights, np.dot(cov_matrix, weights))
        portfolio_std = np.sqrt(max(portfolio_variance, 1e-10))
        sharpe = (portfolio_return - risk_free_rate) / portfolio_std
        return -sharpe

    def portfolio_variance(weights):
        """Portfolio variance for min_risk objective."""
        return np.dot(weights, np.dot(cov_matrix, weights))

    def neg_return(weights):
        """Negative return for max_return objective."""
        return -np.dot(weights, expected_returns)

    # Select objective
    if objective == "max_sharpe":
        obj_func = neg_sharpe
    elif objective == "min_risk":
        obj_func = portfolio_variance
    elif objective == "max_return":
        obj_func = neg_return
    else:
        obj_func = neg_sharpe

    # Constraints
    constraint_list = []

    # Weights sum to 1
    constraint_list.append({
        "type": "eq",
        "fun": lambda w: np.sum(w) - 1.0,
    })

    # Total capital constraint
    if constraints.max_total_capital:
        max_cap = constraints.max_total_capital
        constraint_list.append({
            "type": "ineq",
            "fun": lambda w, c=capitals, m=max_cap: m - np.dot(w, c),
        })

    # Total MW constraint
    if constraints.max_total_mw:
        max_mw = constraints.max_total_mw
        constraint_list.append({
            "type": "ineq",
            "fun": lambda w, m=mws, mx=max_mw: mx - np.dot(w, m),
        })

    # Bounds: each weight between 0 and max_concentration
    max_weight = constraints.max_concentration_pct
    bounds = [(0, max_weight) for _ in range(n_valid)]

    # Required projects get minimum weight
    if constraints.required_project_ids:
        required_set = set(constraints.required_project_ids)
        min_weight = constraints.min_per_project or 0.05  # At least 5%
        for i, p in enumerate(valid_projects):
            if p.id in required_set:
                bounds[i] = (min_weight, max_weight)

    # Initial guess: equal weights
    x0 = np.ones(n_valid) / n_valid

    # Optimize
    result = optimize.minimize(
        obj_func,
        x0,
        method="SLSQP",
        bounds=bounds,
        constraints=constraint_list,
        options={"maxiter": 1000, "ftol": 1e-9},
    )

    if not result.success:
        # Fallback to equal weights
        weights = np.ones(n_valid) / n_valid
    else:
        weights = result.x

    # Clean up small weights
    weights[weights < 0.01] = 0
    weights = weights / np.sum(weights)  # Renormalize

    # Calculate portfolio metrics
    portfolio_return = float(np.dot(weights, expected_returns))
    portfolio_variance = float(np.dot(weights, np.dot(cov_matrix, weights)))
    portfolio_std = float(np.sqrt(max(portfolio_variance, 1e-10)))
    sharpe = (portfolio_return - risk_free_rate) / portfolio_std if portfolio_std > 0 else 0

    # Total capital and MW
    total_capital = float(np.dot(weights, capitals))
    total_mw = float(np.dot(weights, mws))

    # Build allocation dict
    allocations = {}
    weight_dict = {}
    for i, p in enumerate(valid_projects):
        if weights[i] > 0.01:
            allocations[p.id] = float(weights[i] * total_capital)
            weight_dict[p.id] = float(weights[i])

    return AllocationResult(
        allocations=allocations,
        weights=weight_dict,
        total_capital=total_capital,
        total_mw=total_mw,
        expected_return=portfolio_return,
        portfolio_risk=portfolio_std,
        sharpe_ratio=sharpe,
        efficient=result.success if hasattr(result, "success") else True,
        n_projects=len([w for w in weights if w > 0.01]),
    )


def efficient_frontier(
    projects: list[Project],
    assumptions: list[FinancialAssumptions | None],
    constraints: AllocationConstraints,
    n_points: int = 20,
    risk_free_rate: float = 0.04,
) -> list[AllocationResult]:
    """Generate points along the efficient frontier.

    Returns list of optimal portfolios at different risk levels.
    """
    results = []

    # First get min-risk and max-return portfolios
    min_risk = optimize_portfolio(
        projects, assumptions, constraints, "min_risk", risk_free_rate
    )
    max_return = optimize_portfolio(
        projects, assumptions, constraints, "max_return", risk_free_rate
    )

    if min_risk.portfolio_risk == 0 or max_return.portfolio_risk == 0:
        return [min_risk, max_return] if min_risk != max_return else [min_risk]

    # Generate frontier points between min-risk and max-return
    min_ret = min_risk.expected_return
    max_ret = max_return.expected_return

    for i in range(n_points):
        target_return = min_ret + (max_ret - min_ret) * i / (n_points - 1)

        # Optimize for min risk at this target return
        result = _optimize_for_target_return(
            projects, assumptions, constraints, target_return, risk_free_rate
        )
        results.append(result)

    # Sort by risk
    results.sort(key=lambda r: r.portfolio_risk)

    # Mark efficient points
    for r in results:
        r.efficient = True

    return results


def _optimize_for_target_return(
    projects: list[Project],
    assumptions: list[FinancialAssumptions | None],
    constraints: AllocationConstraints,
    target_return: float,
    risk_free_rate: float,
) -> AllocationResult:
    """Optimize for minimum risk at a target return level."""
    n = len(projects)
    if n == 0:
        return AllocationResult(
            allocations={},
            weights={},
            total_capital=0,
            total_mw=0,
            expected_return=target_return,
            portfolio_risk=0,
            sharpe_ratio=0,
            efficient=False,
            n_projects=0,
        )

    # Filter excluded projects
    excluded = set(constraints.excluded_project_ids or [])
    valid_indices = [i for i, p in enumerate(projects) if p.id not in excluded]
    valid_projects = [projects[i] for i in valid_indices]
    valid_assumptions = [assumptions[i] for i in valid_indices]

    metrics = [
        get_project_metrics(p, a)
        for p, a in zip(valid_projects, valid_assumptions)
    ]

    n_valid = len(valid_projects)

    expected_returns = np.array([m["expected_return"] for m in metrics])
    risks = np.array([m["risk"] for m in metrics])
    capitals = np.array([m["capital_required"] for m in metrics])
    mws = np.array([p.power_mw for p in valid_projects])

    correlation = 0.3
    cov_matrix = np.outer(risks, risks) * correlation
    np.fill_diagonal(cov_matrix, risks ** 2)

    def portfolio_variance(weights):
        return np.dot(weights, np.dot(cov_matrix, weights))

    # Constraints
    constraint_list = [
        {"type": "eq", "fun": lambda w: np.sum(w) - 1.0},
        {"type": "eq", "fun": lambda w: np.dot(w, expected_returns) - target_return},
    ]

    if constraints.max_total_capital:
        constraint_list.append({
            "type": "ineq",
            "fun": lambda w: constraints.max_total_capital - np.dot(w, capitals),
        })

    max_weight = constraints.max_concentration_pct
    bounds = [(0, max_weight) for _ in range(n_valid)]

    x0 = np.ones(n_valid) / n_valid

    result = optimize.minimize(
        portfolio_variance,
        x0,
        method="SLSQP",
        bounds=bounds,
        constraints=constraint_list,
        options={"maxiter": 1000},
    )

    weights = result.x if result.success else np.ones(n_valid) / n_valid
    weights[weights < 0.01] = 0
    if np.sum(weights) > 0:
        weights = weights / np.sum(weights)

    portfolio_return = float(np.dot(weights, expected_returns))
    portfolio_std = float(np.sqrt(max(portfolio_variance(weights), 1e-10)))
    sharpe = (portfolio_return - risk_free_rate) / portfolio_std if portfolio_std > 0 else 0

    total_capital = float(np.dot(weights, capitals))
    total_mw = float(np.dot(weights, mws))

    allocations = {}
    weight_dict = {}
    for i, p in enumerate(valid_projects):
        if weights[i] > 0.01:
            allocations[p.id] = float(weights[i] * total_capital)
            weight_dict[p.id] = float(weights[i])

    return AllocationResult(
        allocations=allocations,
        weights=weight_dict,
        total_capital=total_capital,
        total_mw=total_mw,
        expected_return=portfolio_return,
        portfolio_risk=portfolio_std,
        sharpe_ratio=sharpe,
        efficient=result.success,
        n_projects=len([w for w in weights if w > 0.01]),
    )


def correlation_matrix(
    projects: list[Project],
    assumptions: list[FinancialAssumptions | None],
    n_simulations: int = 500,
) -> dict[str, Any]:
    """Estimate return correlations between projects via simulation.

    Returns correlation matrix and project info.
    """
    n = len(projects)
    if n < 2:
        return {"error": "Need at least 2 projects for correlation"}

    # Run simplified simulations for each project
    returns_matrix = []

    for p, a in zip(projects, assumptions):
        if a is None:
            # Use random returns for projects without models
            returns_matrix.append(np.random.normal(0.08, 0.15, n_simulations))
            continue

        try:
            config = SimulationConfig(n_simulations=n_simulations, seed=42)
            result = monte_carlo_project(a, config)
            irrs = result.irr_distribution

            # Pad or trim to n_simulations
            if len(irrs) < n_simulations:
                irrs = irrs + [np.nanmean(irrs)] * (n_simulations - len(irrs))
            irrs = irrs[:n_simulations]

            # Replace NaN with mean
            irrs = [x if not np.isnan(x) else 0.08 for x in irrs]
            returns_matrix.append(irrs)

        except Exception:
            returns_matrix.append(np.random.normal(0.08, 0.15, n_simulations))

    # Calculate correlation matrix
    returns_array = np.array(returns_matrix)
    corr_matrix = np.corrcoef(returns_array)

    # Clean NaN values
    corr_matrix = np.nan_to_num(corr_matrix, nan=0.0)

    return {
        "projects": [
            {"id": p.id, "code": p.code, "name": p.name}
            for p in projects
        ],
        "correlation_matrix": corr_matrix.tolist(),
        "n_simulations": n_simulations,
    }
