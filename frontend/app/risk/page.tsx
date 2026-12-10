"use client";

import { useState } from "react";
import { PageHeader, Section, Figures, Kpi, ErrorBox, Badge } from "@/components/ui";
import { Chart, CHART } from "@/components/Chart";
import { useApi } from "@/lib/useApi";
import { api } from "@/lib/api";
import { num, pct } from "@/lib/format";

type SurvivalCurve = {
  times: number[];
  survival_prob: number[];
  confidence_lower: number[];
  confidence_upper: number[];
  median_survival: number | null;
  at_risk: number[];
  n_events: number;
  n_censored: number;
};

type SurvivalResponse = {
  survival_curve: SurvivalCurve;
  n_observations: number;
  filters: Record<string, string | null>;
};

type CompetingRisksResponse = {
  competing_risks: {
    times: number[];
    cumulative_incidence: Record<number, number[]>;
    event_counts: Record<number, number>;
  };
  n_observations: number;
  event_types: Record<number, string>;
};

type MarketComparison = Record<
  string,
  {
    n_projects: number;
    n_events: number;
    median_survival_days: number | null;
    median_survival_years: number | null;
    survival_at_1_year: number | null;
    survival_at_3_years: number | null;
  }
>;

type HazardRate = {
  time: number;
  hazard_rate: number;
  hazard_rate_annual: number;
};

type ProjectRiskScore = {
  project_id: number;
  project_code: string;
  project_name: string;
  risk_assessment: {
    overall_score: number;
    probability_of_withdrawal: number;
    probability_of_completion: number;
    expected_delay_months: number;
    risk_level: string;
    drivers: {
      factor: string;
      score: number;
      detail: string;
      weight: number;
    }[];
  };
};

export default function RiskPage() {
  const [marketFilter, setMarketFilter] = useState<string>("");
  const [selectedProject, setSelectedProject] = useState<number | null>(null);
  const [projectRisk, setProjectRisk] = useState<ProjectRiskScore | null>(null);
  const [loadingProject, setLoadingProject] = useState(false);

  const survivalPath = marketFilter
    ? `/risk/survival-curve?market=${encodeURIComponent(marketFilter)}`
    : "/risk/survival-curve";
  const competingPath = marketFilter
    ? `/risk/competing-risks?market=${encodeURIComponent(marketFilter)}`
    : "/risk/competing-risks";

  const { data: survival, error: survivalError } = useApi<SurvivalResponse>(survivalPath);
  const { data: competing, error: competingError } = useApi<CompetingRisksResponse>(competingPath);
  const { data: marketsComparison, error: marketsError } = useApi<{ markets: MarketComparison }>("/risk/markets/comparison");
  const { data: hazardData, error: hazardError } = useApi<{ hazard_rates: HazardRate[] }>("/risk/hazard-rates");
  const { data: projects } = useApi<{ projects: { id: number; code: string; name: string }[] }>("/overview");

  const anyError = survivalError || competingError || marketsError || hazardError;

  // Get unique markets for filter
  const marketOptions = marketsComparison?.markets ? Object.keys(marketsComparison.markets).sort() : [];

  // Load project risk score
  const loadProjectRisk = async (projectId: number) => {
    setLoadingProject(true);
    try {
      const data = await api<ProjectRiskScore>(`/risk/project/${projectId}/score`);
      setProjectRisk(data);
      setSelectedProject(projectId);
    } catch {
      setProjectRisk(null);
    } finally {
      setLoadingProject(false);
    }
  };

  // Prepare survival curve chart data
  const survivalChartData = survival?.survival_curve
    ? [
        {
          x: survival.survival_curve.times.map((t) => t / 365), // Convert to years
          y: survival.survival_curve.survival_prob,
          type: "scatter",
          mode: "lines",
          name: "Survival Probability",
          line: { color: CHART.navy, width: 2 },
        },
        {
          x: survival.survival_curve.times.map((t) => t / 365),
          y: survival.survival_curve.confidence_lower,
          type: "scatter",
          mode: "lines",
          name: "95% CI Lower",
          line: { color: CHART.slate, width: 1, dash: "dash" },
          showlegend: false,
        },
        {
          x: survival.survival_curve.times.map((t) => t / 365),
          y: survival.survival_curve.confidence_upper,
          type: "scatter",
          mode: "lines",
          name: "95% CI Upper",
          line: { color: CHART.slate, width: 1, dash: "dash" },
          fill: "tonexty",
          fillcolor: "rgba(154, 168, 187, 0.2)",
          showlegend: false,
        },
      ]
    : [];

  // Prepare competing risks chart data
  const competingChartData =
    competing?.competing_risks?.cumulative_incidence && Object.keys(competing.competing_risks.cumulative_incidence).length > 0
      ? Object.entries(competing.competing_risks.cumulative_incidence).map(([eventType, cif], idx) => ({
          x: competing.competing_risks.times.map((t) => t / 365),
          y: cif,
          type: "scatter",
          mode: "lines",
          name: competing.event_types[Number(eventType)] || `Event ${eventType}`,
          line: { color: idx === 0 ? CHART.brick : CHART.steel, width: 2 },
          stackgroup: "one",
        }))
      : [];

  // Hazard rate chart
  const hazardChartData = hazardData?.hazard_rates
    ? [
        {
          x: hazardData.hazard_rates.map((h) => h.time / 365),
          y: hazardData.hazard_rates.map((h) => h.hazard_rate_annual),
          type: "scatter",
          mode: "lines",
          name: "Annual Hazard Rate",
          line: { color: CHART.brick, width: 2 },
        },
      ]
    : [];

  return (
    <div className="animate-fadeIn">
      <PageHeader
        title="Interconnection Risk"
        subtitle="Survival analysis and risk modeling for queue projects"
        actions={
          <select
            className="border border-line px-2 py-1 text-sm"
            value={marketFilter}
            onChange={(e) => setMarketFilter(e.target.value)}
          >
            <option value="">All Markets</option>
            {marketOptions.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        }
      />

      <ErrorBox error={anyError} />

      {/* Summary Stats */}
      {survival?.survival_curve && (
        <Section title="Survival Analysis Summary">
          <Figures min={160}>
            <Kpi
              label="Projects Analyzed"
              value={num(survival.n_observations)}
              note={`${survival.survival_curve.n_events} events, ${survival.survival_curve.n_censored} censored`}
              explain={
                <p>
                  Events are projects that exited the queue (withdrew or completed). Censored observations are projects
                  still active in the queue at the analysis date.
                </p>
              }
            />
            <Kpi
              label="Median Survival"
              value={
                survival.survival_curve.median_survival
                  ? `${(survival.survival_curve.median_survival / 365).toFixed(1)} years`
                  : "Not reached"
              }
              note={survival.survival_curve.median_survival ? `${num(survival.survival_curve.median_survival)} days` : ""}
              explain={<p>Time at which 50% of projects have exited the queue.</p>}
            />
            <Kpi
              label="1-Year Survival"
              value={
                survival.survival_curve.times.length > 0
                  ? pct(
                      survival.survival_curve.survival_prob[
                        survival.survival_curve.times.findIndex((t) => t >= 365) || survival.survival_curve.times.length - 1
                      ]
                    )
                  : "n/a"
              }
              explain={<p>Probability that a project is still in queue after 1 year.</p>}
            />
            <Kpi
              label="3-Year Survival"
              value={
                survival.survival_curve.times.length > 0
                  ? pct(
                      survival.survival_curve.survival_prob[
                        survival.survival_curve.times.findIndex((t) => t >= 1095) || survival.survival_curve.times.length - 1
                      ]
                    )
                  : "n/a"
              }
              explain={<p>Probability that a project is still in queue after 3 years.</p>}
            />
          </Figures>
        </Section>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Kaplan-Meier Survival Curve */}
        <Section title="Kaplan-Meier Survival Curve">
          {survival?.survival_curve && survivalChartData.length > 0 ? (
            <>
              <Chart
                data={survivalChartData}
                layout={{
                  xaxis: { title: "Years in Queue" },
                  yaxis: { title: "Survival Probability", range: [0, 1.05] },
                  showlegend: true,
                }}
                height={300}
              />
              <p className="text-xs text-muted mt-2">
                Shows the probability that a project remains in the queue over time. Shaded area represents 95% confidence
                interval. Censored observations are projects still active at the analysis date.
              </p>
            </>
          ) : (
            <p className="text-muted text-sm">No survival data available. Import LBNL data from the Data page.</p>
          )}
        </Section>

        {/* Competing Risks */}
        <Section title="Competing Risks: Withdrawal vs Completion">
          {competing?.competing_risks && competingChartData.length > 0 ? (
            <>
              <Chart
                data={competingChartData}
                layout={{
                  xaxis: { title: "Years in Queue" },
                  yaxis: { title: "Cumulative Incidence", range: [0, 1] },
                  showlegend: true,
                }}
                height={300}
              />
              <p className="text-xs text-muted mt-2">
                Shows the probability of each outcome type over time. Withdrawal and completion are competing risks - a
                project can only experience one outcome.
              </p>
            </>
          ) : (
            <p className="text-muted text-sm">No competing risks data available.</p>
          )}
        </Section>
      </div>

      {/* Hazard Rate */}
      <Section title="Time-Varying Hazard Rate">
        {hazardData?.hazard_rates && hazardChartData.length > 0 ? (
          <>
            <Chart
              data={hazardChartData}
              layout={{
                xaxis: { title: "Years in Queue" },
                yaxis: { title: "Annual Hazard Rate" },
              }}
              height={260}
            />
            <p className="text-xs text-muted mt-2">
              The hazard rate shows how the instantaneous risk of exiting the queue changes over time. Higher values
              indicate periods of elevated risk.
            </p>
          </>
        ) : (
          <p className="text-muted text-sm">No hazard rate data available.</p>
        )}
      </Section>

      {/* Market Comparison */}
      <Section title="Survival by Market">
        {marketsComparison?.markets && Object.keys(marketsComparison.markets).length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-line text-left">
                  <th className="py-2 px-2 font-medium">Market</th>
                  <th className="py-2 px-2 font-medium text-right">Projects</th>
                  <th className="py-2 px-2 font-medium text-right">Events</th>
                  <th className="py-2 px-2 font-medium text-right">Median (Years)</th>
                  <th className="py-2 px-2 font-medium text-right">1-Year Survival</th>
                  <th className="py-2 px-2 font-medium text-right">3-Year Survival</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(marketsComparison.markets)
                  .sort(([, a], [, b]) => b.n_projects - a.n_projects)
                  .map(([market, stats]) => (
                    <tr key={market} className="border-b border-line hover:bg-panel">
                      <td className="py-2 px-2 font-medium">{market}</td>
                      <td className="py-2 px-2 text-right">{num(stats.n_projects)}</td>
                      <td className="py-2 px-2 text-right">{num(stats.n_events)}</td>
                      <td className="py-2 px-2 text-right">
                        {stats.median_survival_years ? stats.median_survival_years.toFixed(1) : "n/a"}
                      </td>
                      <td className="py-2 px-2 text-right">
                        {stats.survival_at_1_year !== null ? pct(stats.survival_at_1_year) : "n/a"}
                      </td>
                      <td className="py-2 px-2 text-right">
                        {stats.survival_at_3_years !== null ? pct(stats.survival_at_3_years) : "n/a"}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-muted text-sm">No market comparison data available.</p>
        )}
      </Section>

      {/* Project Risk Lookup */}
      <Section title="Individual Project Risk Assessment">
        <div className="mb-4">
          <label className="text-sm font-medium mr-2">Select Project:</label>
          <select
            className="border border-line px-2 py-1 text-sm min-w-[200px]"
            value={selectedProject ?? ""}
            onChange={(e) => {
              const id = Number(e.target.value);
              if (id) loadProjectRisk(id);
            }}
          >
            <option value="">Choose a project...</option>
            {(projects as { projects?: { id: number; code: string; name: string }[] })?.projects?.slice(0, 50).map((p) => (
              <option key={p.id} value={p.id}>
                {p.code} - {p.name}
              </option>
            ))}
          </select>
        </div>

        {loadingProject && <p className="text-muted text-sm">Loading risk assessment...</p>}

        {projectRisk && (
          <div className="border border-line p-4 animate-scaleIn">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h3 className="font-medium">{projectRisk.project_code}</h3>
                <p className="text-sm text-muted">{projectRisk.project_name}</p>
              </div>
              <Badge
                kind={
                  projectRisk.risk_assessment.risk_level === "low"
                    ? "pos"
                    : projectRisk.risk_assessment.risk_level === "critical"
                      ? "neg"
                      : projectRisk.risk_assessment.risk_level === "high"
                        ? "warn"
                        : "neutral"
                }
              >
                {projectRisk.risk_assessment.risk_level.toUpperCase()} RISK
              </Badge>
            </div>

            <Figures min={130}>
              <Kpi label="Risk Score" value={num(projectRisk.risk_assessment.overall_score, 0)} note="0-100 scale" />
              <Kpi label="P(Withdrawal)" value={pct(projectRisk.risk_assessment.probability_of_withdrawal)} />
              <Kpi label="P(Completion)" value={pct(projectRisk.risk_assessment.probability_of_completion)} />
              <Kpi
                label="Expected Delay"
                value={`${num(projectRisk.risk_assessment.expected_delay_months, 1)} months`}
              />
            </Figures>

            <h4 className="text-sm font-medium mt-4 mb-2">Risk Drivers</h4>
            <div className="space-y-2">
              {projectRisk.risk_assessment.drivers.map((d) => (
                <div key={d.factor} className="flex items-center justify-between text-sm border-b border-line pb-2">
                  <div>
                    <span className="font-medium">{d.factor}</span>
                    <span className="text-muted ml-2">({pct(d.weight)} weight)</span>
                  </div>
                  <div className="flex items-center gap-4">
                    <span className="text-muted text-xs">{d.detail}</span>
                    <span className="font-medium">{num(d.score, 0)}/100</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </Section>

      <div className="mt-4 text-xs text-muted">
        <p>
          Survival analysis uses Kaplan-Meier estimation with Greenwood standard errors for confidence intervals. Projects
          are right-censored if still active at the analysis date. Competing risks analysis uses the Aalen-Johansen
          estimator.
          {marketFilter && ` Filtered to market: ${marketFilter}.`}
        </p>
      </div>
    </div>
  );
}
