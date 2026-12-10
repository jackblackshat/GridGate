"use client";

import { useState } from "react";
import { PageHeader, Section, Figures, Kpi, ErrorBox, Badge } from "@/components/ui";
import { Chart, CHART } from "@/components/Chart";
import { useApi } from "@/lib/useApi";
import { num, pct } from "@/lib/format";
import { GeoView } from "@/components/maps/GeoView";

type QueueSummary = {
  total_projects: number;
  total_mw: number;
  total_mwh: number;
  avg_project_size_mw: number;
  avg_wait_days: number;
  median_wait_days: number;
  avg_wait_years: number;
  projects_by_stage: Record<string, { count: number; mw: number }>;
  filters_applied: Record<string, string | number | null>;
};

type RegionalData = {
  state: string;
  market: string;
  project_count: number;
  total_mw: number;
  total_mwh: number;
}[];

type TechnologyMix = {
  total_mw: number;
  total_projects: number;
  market: string | null;
  technologies: {
    technology: string;
    count: number;
    mw: number;
    mwh: number;
    pct_of_total: number;
  }[];
};

type MarketComparison = {
  market: string;
  total_projects: number;
  active_projects: number;
  operational_projects: number;
  total_mw: number;
  avg_project_size_mw: number;
  avg_wait_days: number;
  avg_wait_years: number;
}[];

type ProjectDetail = {
  id: number;
  code: string;
  name: string;
  power_mw: number;
  energy_mwh: number;
  state: string;
  market: string;
  stage: string;
  queue_status: string;
  technology: string;
};

export default function GridPage() {
  const [marketFilter, setMarketFilter] = useState<string>("");
  const [regionFilter, setRegionFilter] = useState<string | null>(null);
  const [mapMetric, setMapMetric] = useState<"total_mw" | "project_count" | "avg_days">("total_mw");
  const [geoGroupBy, setGeoGroupBy] = useState<"state" | "market">("state");

  const summaryPath = marketFilter ? `/grid/summary?market=${encodeURIComponent(marketFilter)}` : "/grid/summary";
  const techPath = marketFilter ? `/grid/technology-mix?market=${encodeURIComponent(marketFilter)}` : "/grid/technology-mix";

  const { data: summary, error: summaryError, loading: summaryLoading } = useApi<QueueSummary>(summaryPath);
  const { data: regional, error: regionalError } = useApi<RegionalData>("/grid/regional");
  const { data: techMix, error: techError } = useApi<TechnologyMix>(techPath);
  const { data: markets, error: marketsError } = useApi<MarketComparison>("/grid/markets");

  // Fetch projects for selected region drill-down
  const regionProjectsPath = regionFilter
    ? `/geo/projects?${geoGroupBy === "state" ? "state" : "market"}=${encodeURIComponent(regionFilter)}&limit=50`
    : null;
  const { data: regionProjects, loading: regionLoading } = useApi<ProjectDetail[]>(regionProjectsPath);

  const anyError = summaryError || regionalError || techError || marketsError;

  // Get unique markets for filter dropdown
  const marketOptions = markets ? [...new Set(markets.map((m) => m.market))].sort() : [];

  // Prepare chart data
  const stageChartData = summary?.projects_by_stage
    ? [
        {
          x: Object.keys(summary.projects_by_stage),
          y: Object.values(summary.projects_by_stage).map((v) => v.mw),
          type: "bar",
          marker: { color: CHART.navy },
          name: "MW",
        },
      ]
    : [];

  const techChartData = techMix?.technologies
    ? [
        {
          labels: techMix.technologies.map((t) => t.technology),
          values: techMix.technologies.map((t) => t.mw),
          type: "pie",
          hole: 0.4,
          marker: {
            colors: [CHART.navy, CHART.steel, CHART.slate, "#6b7c94", "#3d5173"],
          },
          textinfo: "label+percent",
        },
      ]
    : [];

  const regionalChartData = regional
    ? [
        {
          x: regional.slice(0, 15).map((r) => r.state),
          y: regional.slice(0, 15).map((r) => r.total_mw),
          type: "bar",
          marker: { color: CHART.steel },
          name: "MW",
        },
      ]
    : [];

  return (
    <div className="animate-fadeIn">
      <PageHeader
        title="Grid Intelligence"
        subtitle="Interconnection queue analytics from LBNL Queued Up 2025 data"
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

      {/* Interactive Map */}
      <Section
        title="Geographic Distribution"
        right={
          <div className="flex items-center gap-4">
            {regionFilter && (
              <button
                className="text-xs text-link hover:underline"
                onClick={() => setRegionFilter(null)}
              >
                Clear filter: {regionFilter}
              </button>
            )}
            <select
              className="text-xs border border-line px-2 py-1"
              value={geoGroupBy}
              onChange={(e) => {
                setGeoGroupBy(e.target.value as typeof geoGroupBy);
                setRegionFilter(null);
              }}
            >
              <option value="state">By State/Region</option>
              <option value="market">By Market/ISO</option>
            </select>
            <select
              className="text-xs border border-line px-2 py-1"
              value={mapMetric}
              onChange={(e) => setMapMetric(e.target.value as typeof mapMetric)}
            >
              <option value="total_mw">Capacity (MW)</option>
              <option value="project_count">Project Count</option>
              <option value="avg_days">Avg Queue Time</option>
            </select>
          </div>
        }
      >
        <div className="bg-navy rounded-lg overflow-hidden">
          <GeoView
            metric={mapMetric}
            groupBy={geoGroupBy}
            selectedRegion={regionFilter}
            onRegionClick={(region) => {
              setRegionFilter(region === regionFilter ? null : region);
            }}
          />
        </div>
        <p className="text-xs text-muted mt-2">
          Click a state or region to see project details below.
        </p>
      </Section>

      {/* Region Drill-Down Panel */}
      {regionFilter && (
        <div className="animate-slideIn">
          <Section
            title={`Projects in ${regionFilter}`}
            right={
              <button
                onClick={() => setRegionFilter(null)}
                className="flex items-center gap-2 text-xs text-muted hover:text-navy group"
              >
                <span className="flex items-center justify-center w-6 h-6 rounded-full bg-panel group-hover:bg-navy group-hover:text-white transition-all">
                  <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
                  </svg>
                </span>
                <span>Back to map</span>
              </button>
            }
          >
          {regionLoading ? (
            <div className="flex items-center gap-2 text-muted text-sm py-4">
              <div className="w-4 h-4 border-2 border-muted/30 border-t-muted rounded-full animate-spin" />
              Loading projects...
            </div>
          ) : regionProjects && regionProjects.length > 0 ? (
            <div>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
                <div className="bg-panel rounded-lg p-3">
                  <div className="text-xs text-muted uppercase tracking-wide">Projects</div>
                  <div className="text-xl font-semibold text-navy">{regionProjects.length}</div>
                </div>
                <div className="bg-panel rounded-lg p-3">
                  <div className="text-xs text-muted uppercase tracking-wide">Total Capacity</div>
                  <div className="text-xl font-semibold text-navy">
                    {num(regionProjects.reduce((sum, p) => sum + (p.power_mw || 0), 0), 0)} MW
                  </div>
                </div>
                <div className="bg-panel rounded-lg p-3">
                  <div className="text-xs text-muted uppercase tracking-wide">Total Energy</div>
                  <div className="text-xl font-semibold text-navy">
                    {num(regionProjects.reduce((sum, p) => sum + (p.energy_mwh || 0), 0), 0)} MWh
                  </div>
                </div>
                <div className="bg-panel rounded-lg p-3">
                  <div className="text-xs text-muted uppercase tracking-wide">Avg Size</div>
                  <div className="text-xl font-semibold text-navy">
                    {num(regionProjects.reduce((sum, p) => sum + (p.power_mw || 0), 0) / regionProjects.length, 1)} MW
                  </div>
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-line text-left bg-panel">
                      <th className="py-2 px-3 font-medium">Project</th>
                      <th className="py-2 px-3 font-medium text-right">MW</th>
                      <th className="py-2 px-3 font-medium text-right">MWh</th>
                      <th className="py-2 px-3 font-medium">Stage</th>
                      <th className="py-2 px-3 font-medium">Status</th>
                      <th className="py-2 px-3 font-medium">Technology</th>
                    </tr>
                  </thead>
                  <tbody>
                    {regionProjects.slice(0, 20).map((p) => (
                      <tr key={p.id} className="border-b border-line hover:bg-panel/50">
                        <td className="py-2 px-3">
                          <a href={`/projects/${p.id}`} className="text-link hover:underline font-medium">
                            {p.name}
                          </a>
                          <div className="text-[10px] text-muted">{p.code}</div>
                        </td>
                        <td className="py-2 px-3 text-right font-medium">{num(p.power_mw, 0)}</td>
                        <td className="py-2 px-3 text-right text-muted">{num(p.energy_mwh, 0)}</td>
                        <td className="py-2 px-3">
                          <Badge kind="neutral">{p.stage?.replace(/_/g, " ") || "—"}</Badge>
                        </td>
                        <td className="py-2 px-3">
                          <Badge kind={p.queue_status === "operational" ? "pos" : p.queue_status === "withdrawn" ? "neg" : "neutral"}>
                            {p.queue_status || "—"}
                          </Badge>
                        </td>
                        <td className="py-2 px-3 text-muted text-xs">{p.technology || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {regionProjects.length > 20 && (
                <p className="text-xs text-muted mt-2 text-center">
                  Showing 20 of {regionProjects.length} projects. <a href="/projects" className="text-link">View all →</a>
                </p>
              )}
            </div>
          ) : (
            <p className="text-muted text-sm py-4">No projects found in this region.</p>
          )}
          </Section>
        </div>
      )}

      {/* Summary KPIs */}
      <Section title="Queue Summary">
        {summaryLoading ? (
          <p className="text-muted text-sm">Loading queue data...</p>
        ) : summary ? (
          <Figures min={140}>
            <Kpi
              label="Projects in Queue"
              value={num(summary.total_projects)}
              note="Active, non-withdrawn"
              explain={<p>Count of projects currently in interconnection queue, excluding withdrawn projects.</p>}
            />
            <Kpi
              label="Total Capacity"
              value={`${num(summary.total_mw, 0)} MW`}
              note={`${num(summary.total_mwh, 0)} MWh`}
              explain={<p>Aggregate nameplate capacity of all projects in queue.</p>}
            />
            <Kpi
              label="Avg Project Size"
              value={`${num(summary.avg_project_size_mw, 1)} MW`}
              explain={<p>Average project capacity in queue.</p>}
            />
            <Kpi
              label="Avg Wait Time"
              value={`${summary.avg_wait_years} years`}
              note={`${num(summary.avg_wait_days)} days`}
              explain={<p>Average time projects have spent in the interconnection queue.</p>}
            />
            <Kpi
              label="Median Wait Time"
              value={`${num(summary.median_wait_days)} days`}
              explain={<p>Median time in queue (less affected by outliers than average).</p>}
            />
          </Figures>
        ) : (
          <p className="text-muted text-sm">No data available. Import LBNL data from the Data page.</p>
        )}
      </Section>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Stage Distribution */}
        <Section title="Capacity by Development Stage">
          {summary?.projects_by_stage && Object.keys(summary.projects_by_stage).length > 0 ? (
            <Chart
              data={stageChartData}
              layout={{
                xaxis: { title: "Stage", tickangle: -45 },
                yaxis: { title: "MW" },
              }}
              height={280}
            />
          ) : (
            <p className="text-muted text-sm">No stage data available.</p>
          )}
        </Section>

        {/* Technology Mix */}
        <Section title="Technology Mix">
          {techMix?.technologies && techMix.technologies.length > 0 ? (
            <Chart
              data={techChartData}
              layout={{
                showlegend: true,
                legend: { orientation: "v", x: 1, y: 0.5 },
              }}
              height={280}
            />
          ) : (
            <p className="text-muted text-sm">No technology data available.</p>
          )}
        </Section>
      </div>

      {/* Regional Breakdown */}
      <Section title="Top States by Queue Capacity">
        {regional && regional.length > 0 ? (
          <Chart
            data={regionalChartData}
            layout={{
              xaxis: { title: "State" },
              yaxis: { title: "MW" },
            }}
            height={260}
          />
        ) : (
          <p className="text-muted text-sm">No regional data available.</p>
        )}
      </Section>

      {/* Market Comparison Table */}
      <Section title="Market Comparison">
        {markets && markets.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-line text-left">
                  <th className="py-2 px-2 font-medium">Market/ISO</th>
                  <th className="py-2 px-2 font-medium text-right">Projects</th>
                  <th className="py-2 px-2 font-medium text-right">Total MW</th>
                  <th className="py-2 px-2 font-medium text-right">Avg Size (MW)</th>
                  <th className="py-2 px-2 font-medium text-right">Avg Wait (Years)</th>
                  <th className="py-2 px-2 font-medium text-right">Active</th>
                  <th className="py-2 px-2 font-medium text-right">Operational</th>
                </tr>
              </thead>
              <tbody>
                {markets.map((m) => (
                  <tr key={m.market} className="border-b border-line hover:bg-panel">
                    <td className="py-2 px-2 font-medium">{m.market}</td>
                    <td className="py-2 px-2 text-right">{num(m.total_projects)}</td>
                    <td className="py-2 px-2 text-right">{num(m.total_mw, 0)}</td>
                    <td className="py-2 px-2 text-right">{num(m.avg_project_size_mw, 1)}</td>
                    <td className="py-2 px-2 text-right">{m.avg_wait_years}</td>
                    <td className="py-2 px-2 text-right">{num(m.active_projects)}</td>
                    <td className="py-2 px-2 text-right">{num(m.operational_projects)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-muted text-sm">No market data available.</p>
        )}
      </Section>

      {/* Technology Details Table */}
      {techMix?.technologies && techMix.technologies.length > 0 && (
        <Section title="Technology Breakdown">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-line text-left">
                  <th className="py-2 px-2 font-medium">Technology</th>
                  <th className="py-2 px-2 font-medium text-right">Projects</th>
                  <th className="py-2 px-2 font-medium text-right">MW</th>
                  <th className="py-2 px-2 font-medium text-right">MWh</th>
                  <th className="py-2 px-2 font-medium text-right">% of Total</th>
                </tr>
              </thead>
              <tbody>
                {techMix.technologies.map((t) => (
                  <tr key={t.technology} className="border-b border-line hover:bg-panel">
                    <td className="py-2 px-2">{t.technology}</td>
                    <td className="py-2 px-2 text-right">{num(t.count)}</td>
                    <td className="py-2 px-2 text-right">{num(t.mw, 0)}</td>
                    <td className="py-2 px-2 text-right">{num(t.mwh, 0)}</td>
                    <td className="py-2 px-2 text-right">
                      <Badge kind={t.pct_of_total > 50 ? "pos" : "neutral"}>{pct(t.pct_of_total / 100)}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      <div className="mt-4 text-xs text-muted">
        <p>
          Data source: Lawrence Berkeley National Laboratory - Queued Up 2025 Edition (CC BY 4.0).
          Statistics reflect battery storage projects imported from LBNL data.
          {marketFilter && ` Filtered to market: ${marketFilter}.`}
        </p>
      </div>
    </div>
  );
}
