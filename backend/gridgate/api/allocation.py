"""Portfolio Allocation API endpoints.

Provides portfolio optimization, efficient frontier, and Monte Carlo simulation.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import ModelVersion, Project, get_session
from ..finance.assumptions import FinancialAssumptions
from ..services.monte_carlo import SimulationConfig, monte_carlo_portfolio, monte_carlo_project, scenario_analysis
from ..services.optimization import (
    AllocationConstraints,
    correlation_matrix,
    efficient_frontier,
    optimize_portfolio,
)

router = APIRouter(prefix="/api/allocation", tags=["allocation"])


class OptimizationRequest(BaseModel):
    """Request body for portfolio optimization."""

    project_ids: list[int] = Field(..., description="Project IDs to include")
    max_total_capital: float | None = Field(None, description="Maximum total capital")
    max_total_mw: float | None = Field(None, description="Maximum total MW")
    max_concentration_pct: float = Field(0.30, description="Max % in single project")
    max_per_project: float | None = Field(None, description="Max per project")
    min_per_project: float | None = Field(None, description="Min per project if included")
    required_project_ids: list[int] | None = Field(None, description="Must include")
    excluded_project_ids: list[int] | None = Field(None, description="Must exclude")
    objective: str = Field("max_sharpe", description="Objective: max_sharpe, min_risk, max_return")
    risk_free_rate: float = Field(0.04, description="Risk-free rate for Sharpe ratio")


class SimulationRequest(BaseModel):
    """Request body for Monte Carlo simulation."""

    project_id: int | None = Field(None, description="Single project ID")
    project_ids: list[int] | None = Field(None, description="Portfolio project IDs")
    allocations: dict[int, float] | None = Field(None, description="Capital allocations by project ID")
    n_simulations: int = Field(1000, ge=100, le=10000, description="Number of simulations")
    capex_std_pct: float = Field(0.10, ge=0, le=0.5, description="Capex std dev %")
    revenue_std_pct: float = Field(0.15, ge=0, le=0.5, description="Revenue std dev %")
    opex_std_pct: float = Field(0.05, ge=0, le=0.5, description="Opex std dev %")
    completion_prob: float = Field(0.70, ge=0.1, le=1.0, description="Base completion probability")
    seed: int | None = Field(None, description="Random seed for reproducibility")


class ScenarioRequest(BaseModel):
    """Request body for scenario analysis."""

    project_id: int = Field(..., description="Project ID")
    scenarios: dict[str, dict[str, float]] = Field(
        ...,
        description="Scenarios: {'name': {'capex': 1.1, 'revenue': 0.9}}",
    )


@router.post("/optimize")
def run_optimization(
    request: OptimizationRequest,
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Run portfolio optimization.

    Returns optimal capital allocation across selected projects.
    """
    # Get projects
    projects = db.scalars(
        select(Project).where(Project.id.in_(request.project_ids))
    ).all()

    if not projects:
        raise HTTPException(status_code=404, detail="No projects found")

    # Get latest assumptions for each project
    assumptions = []
    for p in projects:
        if p.model_versions:
            latest_mv = max(p.model_versions, key=lambda mv: mv.version)
            try:
                a = FinancialAssumptions.model_validate(latest_mv.assumptions)
                assumptions.append(a)
            except Exception:
                assumptions.append(None)
        else:
            assumptions.append(None)

    # Build constraints
    constraints = AllocationConstraints(
        max_total_mw=request.max_total_mw,
        max_total_capital=request.max_total_capital,
        max_per_project=request.max_per_project,
        min_per_project=request.min_per_project,
        max_concentration_pct=request.max_concentration_pct,
        required_project_ids=request.required_project_ids,
        excluded_project_ids=request.excluded_project_ids,
    )

    result = optimize_portfolio(
        projects,
        assumptions,
        constraints,
        request.objective,
        request.risk_free_rate,
    )

    # Add project details to result
    project_details = []
    for p in projects:
        if p.id in result.allocations:
            project_details.append({
                "id": p.id,
                "code": p.code,
                "name": p.name,
                "power_mw": p.power_mw,
                "allocation": result.allocations[p.id],
                "weight": result.weights.get(p.id, 0),
            })

    return {
        "optimization": result.to_dict(),
        "projects": project_details,
        "constraints": constraints.to_dict(),
        "objective": request.objective,
    }


@router.get("/frontier")
def get_efficient_frontier(
    ids: str = Query(..., description="Comma-separated project IDs"),
    n_points: int = Query(20, ge=5, le=50, description="Number of frontier points"),
    max_concentration_pct: float = Query(0.30, description="Max concentration"),
    risk_free_rate: float = Query(0.04, description="Risk-free rate"),
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Get efficient frontier data.

    Returns series of optimal portfolios at different risk levels.
    """
    try:
        project_ids = [int(x.strip()) for x in ids.split(",") if x.strip()]
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project ID format")

    projects = db.scalars(
        select(Project).where(Project.id.in_(project_ids))
    ).all()

    if len(projects) < 2:
        raise HTTPException(status_code=400, detail="Need at least 2 projects")

    assumptions = []
    for p in projects:
        if p.model_versions:
            latest_mv = max(p.model_versions, key=lambda mv: mv.version)
            try:
                a = FinancialAssumptions.model_validate(latest_mv.assumptions)
                assumptions.append(a)
            except Exception:
                assumptions.append(None)
        else:
            assumptions.append(None)

    constraints = AllocationConstraints(
        max_concentration_pct=max_concentration_pct,
    )

    frontier = efficient_frontier(
        projects,
        assumptions,
        constraints,
        n_points,
        risk_free_rate,
    )

    return {
        "frontier": [
            {
                "expected_return": f.expected_return,
                "portfolio_risk": f.portfolio_risk,
                "sharpe_ratio": f.sharpe_ratio,
                "n_projects": f.n_projects,
                "weights": f.weights,
            }
            for f in frontier
        ],
        "n_projects": len(projects),
        "n_points": len(frontier),
    }


@router.post("/simulate")
def run_simulation(
    request: SimulationRequest,
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Run Monte Carlo simulation.

    Can simulate single project or portfolio with correlations.
    """
    config = SimulationConfig(
        n_simulations=request.n_simulations,
        seed=request.seed,
        capex_std_pct=request.capex_std_pct,
        revenue_std_pct=request.revenue_std_pct,
        opex_std_pct=request.opex_std_pct,
        completion_prob=request.completion_prob,
    )

    # Single project simulation
    if request.project_id:
        project = db.get(Project, request.project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

        if not project.model_versions:
            raise HTTPException(
                status_code=400,
                detail="Project has no financial model",
            )

        latest_mv = max(project.model_versions, key=lambda mv: mv.version)
        try:
            assumptions = FinancialAssumptions.model_validate(latest_mv.assumptions)
        except Exception as e:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid assumptions: {e}",
            )

        result = monte_carlo_project(assumptions, config)

        return {
            "type": "single_project",
            "project_id": project.id,
            "project_code": project.code,
            "simulation": result.to_dict(),
            "config": {
                "n_simulations": config.n_simulations,
                "capex_std_pct": config.capex_std_pct,
                "revenue_std_pct": config.revenue_std_pct,
                "completion_prob": config.completion_prob,
            },
        }

    # Portfolio simulation
    if request.project_ids and request.allocations:
        projects = db.scalars(
            select(Project).where(Project.id.in_(request.project_ids))
        ).all()

        if not projects:
            raise HTTPException(status_code=404, detail="No projects found")

        # Build projects + assumptions list
        project_assumptions = []
        for p in projects:
            if p.model_versions:
                latest_mv = max(p.model_versions, key=lambda mv: mv.version)
                try:
                    a = FinancialAssumptions.model_validate(latest_mv.assumptions)
                    project_assumptions.append((p, a))
                except Exception:
                    # Skip projects with invalid assumptions
                    pass
            else:
                # Include project but without assumptions
                project_assumptions.append((p, None))

        if not project_assumptions:
            raise HTTPException(
                status_code=400,
                detail="No projects with valid assumptions",
            )

        result = monte_carlo_portfolio(
            project_assumptions,
            request.allocations,
            config,
        )

        return {
            "type": "portfolio",
            "n_projects": len(project_assumptions),
            "total_allocation": sum(request.allocations.values()),
            "simulation": result.to_dict(),
            "config": {
                "n_simulations": config.n_simulations,
                "completion_prob": config.completion_prob,
            },
        }

    raise HTTPException(
        status_code=400,
        detail="Provide either project_id or (project_ids + allocations)",
    )


@router.get("/correlation")
def get_correlation_matrix(
    ids: str = Query(..., description="Comma-separated project IDs"),
    n_simulations: int = Query(500, ge=100, le=2000, description="Simulations for estimation"),
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Get estimated return correlations between projects.

    Uses Monte Carlo simulation to estimate correlation structure.
    """
    try:
        project_ids = [int(x.strip()) for x in ids.split(",") if x.strip()]
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project ID format")

    projects = db.scalars(
        select(Project).where(Project.id.in_(project_ids))
    ).all()

    if len(projects) < 2:
        raise HTTPException(status_code=400, detail="Need at least 2 projects")

    assumptions = []
    for p in projects:
        if p.model_versions:
            latest_mv = max(p.model_versions, key=lambda mv: mv.version)
            try:
                a = FinancialAssumptions.model_validate(latest_mv.assumptions)
                assumptions.append(a)
            except Exception:
                assumptions.append(None)
        else:
            assumptions.append(None)

    return correlation_matrix(projects, assumptions, n_simulations)


@router.post("/scenarios")
def run_scenarios(
    request: ScenarioRequest,
    db: Session = Depends(get_session),
) -> dict[str, Any]:
    """Run deterministic scenario analysis.

    Compares base case with multiple named scenarios.
    """
    project = db.get(Project, request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if not project.model_versions:
        raise HTTPException(status_code=400, detail="Project has no financial model")

    latest_mv = max(project.model_versions, key=lambda mv: mv.version)
    try:
        assumptions = FinancialAssumptions.model_validate(latest_mv.assumptions)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid assumptions: {e}")

    results = scenario_analysis(assumptions, request.scenarios)

    return {
        "project_id": project.id,
        "project_code": project.code,
        "scenarios": results,
    }
