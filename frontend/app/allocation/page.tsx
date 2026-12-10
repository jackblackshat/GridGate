"use client";

import { useState } from "react";
import { PageHeader, Section, Figures, Kpi, ErrorBox, Badge } from "@/components/ui";
import { Chart, CHART } from "@/components/Chart";
import { useApi } from "@/lib/useApi";
import { post } from "@/lib/api";
import { usd, num, pct } from "@/lib/format";

type Project = {
  id: number;
  code: string;
  name: string;
  power_mw: number;
  model_version: number | null;
};

type AllocationResult = {
  optimization: {
    allocations: Record<number, number>;
    weights: Record<number, number>;
    total_capital: number;
    total_mw: number;
    expected_return: number;
    portfolio_risk: number;
    sharpe_ratio: number;
    efficient: boolean;
    n_projects: number;
  };
  projects: {
    id: number;
    code: string;
    name: string;
    power_mw: number;
    allocation: number;
    weight: number;
  }[];
  constraints: Record<string, unknown>;
  objective: string;
};

type FrontierPoint = {
  expected_return: number;
  portfolio_risk: number;
  sharpe_ratio: number;
  n_projects: number;
  weights: Record<number, number>;
};

type SimulationResult = {
  type: string;
  simulation: {
    irr_distribution: number[];
    npv_distribution: number[];
    percentiles: Record<string, { irr: number | null; npv: number }>;
    probability_of_loss: number;
    expected_irr: number;
    expected_npv: number;
    value_at_risk_95: number;
    conditional_var_95: number;
    n_simulations: number;
    n_failed: number;
  };
};

export default function AllocationPage() {
  const [selectedProjects, setSelectedProjects] = useState<number[]>([]);
  const [maxConcentration, setMaxConcentration] = useState(0.3);
  const [maxCapital, setMaxCapital] = useState<number | null>(null);
  const [objective, setObjective] = useState("max_sharpe");

  const [optimizationResult, setOptimizationResult] = useState<AllocationResult | null>(null);
  const [frontierData, setFrontierData] = useState<FrontierPoint[] | null>(null);
  const [simulationResult, setSimulationResult] = useState<SimulationResult | null>(null);

  const [loading, setLoading] = useState(false);
  const [simLoading, setSimLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const { data: overview } = useApi<{ projects: Project[] }>("/overview");
  const projects = overview?.projects || [];

  // Filter projects with financial models
  const eligibleProjects = projects.filter((p) => p.model_version !== null);

  const toggleProject = (id: number) => {
    setSelectedProjects((prev) => (prev.includes(id) ? prev.filter((p) => p !== id) : [...prev, id]));
  };

  const selectAll = () => {
    setSelectedProjects(eligibleProjects.map((p) => p.id));
  };

  const clearSelection = () => {
    setSelectedProjects([]);
  };

  const runOptimization = async () => {
    if (selectedProjects.length < 2) {
      setError("Select at least 2 projects for optimization");
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const result = await post<AllocationResult>("/allocation/optimize", {
        project_ids: selectedProjects,
        max_concentration_pct: maxConcentration,
        max_total_capital: maxCapital,
        objective,
      });
      setOptimizationResult(result);

      // Also fetch efficient frontier
      const frontierResult = await fetch(
        `/api/allocation/frontier?ids=${selectedProjects.join(",")}&max_concentration_pct=${maxConcentration}`
      ).then((r) => r.json());
      setFrontierData(frontierResult.frontier || []);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  };

  const runSimulation = async () => {
    if (!optimizationResult) return;

    setSimLoading(true);
    try {
      const result = await post<SimulationResult>("/allocation/simulate", {
        project_ids: selectedProjects,
        allocations: optimizationResult.optimization.allocations,
        n_simulations: 1000,
        completion_prob: 0.7,
      });
      setSimulationResult(result);
    } catch (e) {
      setError(e);
    } finally {
      setSimLoading(false);
    }
  };

  // Chart data for allocation pie
  const allocationChartData = optimizationResult?.projects
    ? [
        {
          labels: optimizationResult.projects.map((p) => p.code),
          values: optimizationResult.projects.map((p) => p.weight * 100),
          type: "pie",
          hole: 0.4,
          marker: {
            colors: [CHART.navy, CHART.steel, CHART.slate, "#6b7c94", "#3d5173", "#1e3a5f", "#7a8fa6"],
          },
          textinfo: "label+percent",
        },
      ]
    : [];

  // Efficient frontier chart
  const frontierChartData = frontierData
    ? [
        {
          x: frontierData.map((p) => p.portfolio_risk * 100),
          y: frontierData.map((p) => p.expected_return * 100),
          type: "scatter",
          mode: "lines+markers",
          name: "Efficient Frontier",
          line: { color: CHART.navy, width: 2 },
          marker: { size: 6 },
        },
        ...(optimizationResult
          ? [
              {
                x: [optimizationResult.optimization.portfolio_risk * 100],
                y: [optimizationResult.optimization.expected_return * 100],
                type: "scatter",
                mode: "markers",
                name: "Current Portfolio",
                marker: { color: CHART.brick, size: 12, symbol: "star" },
              },
            ]
          : []),
      ]
    : [];

  // NPV distribution histogram
  const npvHistogramData = simulationResult?.simulation?.npv_distribution
    ? [
        {
          x: simulationResult.simulation.npv_distribution,
          type: "histogram",
          nbinsx: 30,
          marker: { color: CHART.steel },
          name: "NPV Distribution",
        },
      ]
    : [];

  return (
    <div className="animate-fadeIn">
      <PageHeader
        title="Portfolio Allocation"
        subtitle="Optimize capital allocation across development projects"
      />

      <ErrorBox error={error} />

      {/* Project Selection */}
      <Section
        title="Project Selection"
        right={
          <div className="flex gap-2">
            <button className="text-xs text-navy underline" onClick={selectAll}>
              Select All
            </button>
            <button className="text-xs text-navy underline" onClick={clearSelection}>
              Clear
            </button>
          </div>
        }
      >
        {eligibleProjects.length === 0 ? (
          <p className="text-muted text-sm">
            No projects with financial models available. Add assumptions to projects via Project Underwriting.
          </p>
        ) : (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-2 max-h-[300px] overflow-y-auto">
            {eligibleProjects.map((p) => (
              <label
                key={p.id}
                className={`flex items-center gap-2 p-2 border cursor-pointer hover:bg-panel ${
                  selectedProjects.includes(p.id) ? "border-navy bg-panel" : "border-line"
                }`}
              >
                <input
                  type="checkbox"
                  checked={selectedProjects.includes(p.id)}
                  onChange={() => toggleProject(p.id)}
                  className="accent-navy"
                />
                <div className="min-w-0">
                  <div className="font-medium text-sm truncate">{p.code}</div>
                  <div className="text-xs text-muted">{num(p.power_mw)} MW</div>
                </div>
              </label>
            ))}
          </div>
        )}
        <p className="text-xs text-muted mt-2">{selectedProjects.length} projects selected</p>
      </Section>

      {/* Optimization Controls */}
      <Section title="Optimization Parameters">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div>
            <label className="text-sm font-medium block mb-1">Objective</label>
            <select
              className="w-full border border-line px-2 py-1.5 text-sm"
              value={objective}
              onChange={(e) => setObjective(e.target.value)}
            >
              <option value="max_sharpe">Max Sharpe Ratio</option>
              <option value="min_risk">Minimum Risk</option>
              <option value="max_return">Maximum Return</option>
            </select>
          </div>
          <div>
            <label className="text-sm font-medium block mb-1">Max Concentration</label>
            <input
              type="number"
              className="w-full border border-line px-2 py-1.5 text-sm"
              value={maxConcentration * 100}
              onChange={(e) => setMaxConcentration(Number(e.target.value) / 100)}
              min={5}
              max={100}
              step={5}
            />
            <span className="text-xs text-muted">% per project</span>
          </div>
          <div>
            <label className="text-sm font-medium block mb-1">Max Total Capital</label>
            <input
              type="number"
              className="w-full border border-line px-2 py-1.5 text-sm"
              value={maxCapital ?? ""}
              onChange={(e) => setMaxCapital(e.target.value ? Number(e.target.value) : null)}
              placeholder="No limit"
            />
            <span className="text-xs text-muted">$ (optional)</span>
          </div>
          <div className="flex items-end">
            <button
              className="btn-primary w-full"
              onClick={runOptimization}
              disabled={loading || selectedProjects.length < 2}
            >
              {loading ? "Optimizing..." : "Run Optimization"}
            </button>
          </div>
        </div>
      </Section>

      {/* Optimization Results */}
      {optimizationResult && (
        <div className="animate-fadeIn">
          <Section title="Optimal Allocation">
            <Figures min={140}>
              <Kpi
                label="Expected Return"
                value={pct(optimizationResult.optimization.expected_return)}
                explain={<p>Portfolio expected return based on weighted average of project IRRs.</p>}
              />
              <Kpi
                label="Portfolio Risk"
                value={pct(optimizationResult.optimization.portfolio_risk)}
                note="Standard deviation"
                explain={<p>Portfolio volatility based on correlation structure.</p>}
              />
              <Kpi
                label="Sharpe Ratio"
                value={num(optimizationResult.optimization.sharpe_ratio, 2)}
                explain={<p>Risk-adjusted return: (Return - Risk Free) / Risk. Higher is better.</p>}
              />
              <Kpi label="Total Capital" value={usd(optimizationResult.optimization.total_capital)} />
              <Kpi label="Total MW" value={`${num(optimizationResult.optimization.total_mw, 0)} MW`} />
              <Kpi label="Projects" value={num(optimizationResult.optimization.n_projects)} />
            </Figures>
          </Section>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* Allocation Chart */}
            <Section title="Portfolio Weights">
              {allocationChartData.length > 0 ? (
                <Chart
                  data={allocationChartData}
                  layout={{
                    showlegend: true,
                    legend: { orientation: "v", x: 1, y: 0.5 },
                  }}
                  height={280}
                />
              ) : (
                <p className="text-muted text-sm">No allocation data.</p>
              )}
            </Section>

            {/* Efficient Frontier */}
            <Section title="Efficient Frontier">
              {frontierChartData.length > 0 ? (
                <Chart
                  data={frontierChartData}
                  layout={{
                    xaxis: { title: "Risk (%)" },
                    yaxis: { title: "Expected Return (%)" },
                    showlegend: true,
                  }}
                  height={280}
                />
              ) : (
                <p className="text-muted text-sm">No frontier data.</p>
              )}
            </Section>
          </div>

          {/* Allocation Table */}
          <Section title="Project Allocations">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-line text-left">
                    <th className="py-2 px-2 font-medium">Project</th>
                    <th className="py-2 px-2 font-medium">Name</th>
                    <th className="py-2 px-2 font-medium text-right">MW</th>
                    <th className="py-2 px-2 font-medium text-right">Weight</th>
                    <th className="py-2 px-2 font-medium text-right">Allocation</th>
                  </tr>
                </thead>
                <tbody>
                  {optimizationResult.projects
                    .sort((a, b) => b.weight - a.weight)
                    .map((p) => (
                      <tr key={p.id} className="border-b border-line hover:bg-panel">
                        <td className="py-2 px-2 font-medium">{p.code}</td>
                        <td className="py-2 px-2 text-muted">{p.name}</td>
                        <td className="py-2 px-2 text-right">{num(p.power_mw)}</td>
                        <td className="py-2 px-2 text-right">
                          <Badge kind={p.weight > 0.2 ? "pos" : "neutral"}>{pct(p.weight)}</Badge>
                        </td>
                        <td className="py-2 px-2 text-right">{usd(p.allocation)}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </Section>

          {/* Monte Carlo Simulation */}
          <Section
            title="Monte Carlo Simulation"
            right={
              <button className="text-xs btn-secondary" onClick={runSimulation} disabled={simLoading}>
                {simLoading ? "Running..." : "Run Simulation"}
              </button>
            }
          >
            {simulationResult ? (
              <div className="animate-scaleIn">
                <Figures min={140}>
                  <Kpi
                    label="Expected NPV"
                    value={usd(simulationResult.simulation.expected_npv)}
                    explain={<p>Average NPV across all simulation scenarios.</p>}
                  />
                  <Kpi
                    label="P(Loss)"
                    value={pct(simulationResult.simulation.probability_of_loss)}
                    tone={simulationResult.simulation.probability_of_loss > 0.3 ? "text-neg" : ""}
                    explain={<p>Probability that portfolio NPV is negative.</p>}
                  />
                  <Kpi
                    label="VaR (95%)"
                    value={usd(simulationResult.simulation.value_at_risk_95)}
                    explain={<p>5th percentile NPV - 95% of outcomes are better than this.</p>}
                  />
                  <Kpi
                    label="CVaR (95%)"
                    value={usd(simulationResult.simulation.conditional_var_95)}
                    explain={<p>Average of worst 5% of outcomes - expected loss in tail scenarios.</p>}
                  />
                  <Kpi label="Simulations" value={num(simulationResult.simulation.n_simulations)} />
                  <Kpi label="Failed Scenarios" value={num(simulationResult.simulation.n_failed)} />
                </Figures>

                {npvHistogramData.length > 0 && (
                  <div className="mt-4">
                    <h4 className="text-sm font-medium mb-2">NPV Distribution</h4>
                    <Chart
                      data={npvHistogramData}
                      layout={{
                        xaxis: { title: "NPV ($)" },
                        yaxis: { title: "Frequency" },
                        showlegend: false,
                      }}
                      height={240}
                    />
                  </div>
                )}

                {/* Percentiles Table */}
                <div className="mt-4">
                  <h4 className="text-sm font-medium mb-2">NPV Percentiles</h4>
                  <div className="grid grid-cols-7 gap-2 text-sm">
                    {["5", "10", "25", "50", "75", "90", "95"].map((p) => (
                      <div key={p} className="text-center border border-line p-2">
                        <div className="text-muted text-xs">P{p}</div>
                        <div className="font-medium">
                          {simulationResult.simulation.percentiles[p]
                            ? usd(simulationResult.simulation.percentiles[p].npv)
                            : "n/a"}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              <p className="text-muted text-sm">
                Click &quot;Run Simulation&quot; to perform Monte Carlo analysis on the optimized portfolio. This will simulate
                1,000 scenarios with varying capex, revenue, and completion probability.
              </p>
            )}
          </Section>
        </div>
      )}

      <div className="mt-4 text-xs text-muted">
        <p>
          Portfolio optimization uses mean-variance optimization with configurable constraints. Expected returns are
          derived from project financial models. Risk is estimated based on project characteristics and assumed
          correlation structure.
        </p>
      </div>
    </div>
  );
}
