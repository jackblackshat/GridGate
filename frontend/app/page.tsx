"use client";

import Link from "next/link";
import type { ProjectRow } from "@/lib/api";
import { mult, num, pct, usd } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Badge, ErrorBox, Kpi, PageHeader, Section, SyntheticBanner } from "@/components/ui";
import { CHART, Chart } from "@/components/Chart";

type Overview = {
  total_projects: number;
  active_projects: number;
  synthetic_projects: number;
  aggregate_mw: number;
  aggregate_mwh: number;
  capital_deployed: number;
  remaining_development_spend: number;
  loss_if_all_withdrawn_today: number;
  by_stage: Record<string, { count: number; mw: number }>;
  upcoming_milestones: {
    project_id: number;
    code: string;
    next_milestone: string;
    planned_date: string | null;
  }[];
  flagged_projects: { project_id: number; code: string; reasons: string[] }[];
  latest_model_run: string | null;
  basis: string;
  projects: ProjectRow[];
};

export default function OverviewPage() {
  const { data, error } = useApi<Overview>("/overview");
  return (
    <div className="animate-fadeIn">
      <PageHeader
        title="Overview"
        subtitle={
          data
            ? `Latest model run ${data.latest_model_run?.slice(0, 16).replace("T", " ") ?? "none"} UTC`
            : ""
        }
      />
      <ErrorBox error={error} />
      {data && data.synthetic_projects > 0 && (
        <SyntheticBanner
          label={`${data.synthetic_projects} of ${data.total_projects} projects are synthetic demo records.`}
        />
      )}
      {data && (
        <>
          <div className="figures grid-cols-[repeat(auto-fit,minmax(160px,1fr))]">
            <Kpi
              label="Projects (active / total)"
              value={`${data.active_projects} / ${data.total_projects}`}
            />
            <Kpi label="Aggregate power" value={`${num(data.aggregate_mw)} MW`} note="active projects" />
            <Kpi label="Aggregate energy" value={`${num(data.aggregate_mwh)} MWh`} note="active projects" />
            <Kpi label="Capital deployed" value={usd(data.capital_deployed)} note="incurred, all projects" />
            <Kpi
              label="Remaining dev spend"
              value={usd(data.remaining_development_spend)}
              note="committed + planned"
            />
            <Kpi
              label="Loss if all withdrawn today"
              value={usd(data.loss_if_all_withdrawn_today)}
              tone="text-warn"
              explain={
                <p>
                  Incurred plus committed development costs, less refundable amounts, summed over active
                  projects. {data.basis}
                </p>
              }
            />
            <Kpi
              label="Flagged projects"
              value={String(data.flagged_projects.length)}
              tone={data.flagged_projects.length ? "text-warn" : ""}
            />
          </div>
          <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)] gap-4">
            <Section title="Projects by development stage">
              <Chart
                height={240}
                data={[
                  {
                    type: "bar",
                    orientation: "h",
                    y: Object.keys(data.by_stage),
                    x: Object.values(data.by_stage).map((b) => b.mw),
                    marker: { color: CHART.navy },
                    hovertemplate: "%{y}: %{x} MW<extra></extra>",
                  },
                ]}
                layout={{ margin: { l: 170, r: 10, t: 6, b: 30 }, xaxis: { title: { text: "MW" } } }}
              />
            </Section>
            <div className="min-w-0">
              <Section title="Projects requiring attention">
                {data.flagged_projects.length === 0 ? (
                  <p className="text-muted">No flags.</p>
                ) : (
                  <table className="data">
                    <tbody>
                      {data.flagged_projects.map((f) => (
                        <tr key={f.project_id}>
                          <td>
                            <Link className="link" href={`/projects/${f.project_id}`}>
                              {f.code}
                            </Link>
                          </td>
                          <td className="text-warn">{f.reasons.join("; ")}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
                <p className="text-[11px] text-muted mt-2">
                  Flags combine model outputs with user inputs. The 30% threshold applies to the user-entered
                  probability of COD.
                </p>
              </Section>
              <Section title="Next milestones">
                <table className="data">
                  <tbody>
                    {data.upcoming_milestones.map((m) => (
                      <tr key={m.project_id}>
                        <td>{m.code}</td>
                        <td>{m.next_milestone}</td>
                        <td className="text-muted">{m.planned_date ?? "date not set"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Section>
            </div>
          </div>
          <Section title="Portfolio snapshot (latest model version per project)">
            <table className="data">
              <thead>
                <tr>
                  <th>Code</th>
                  <th>Project</th>
                  <th>Stage</th>
                  <th className="r">MW</th>
                  <th className="r">Deployed</th>
                  <th className="r">P(COD) input</th>
                  <th className="r">Project NPV</th>
                  <th className="r">Risk-adj. NPV</th>
                  <th className="r">Min DSCR</th>
                  <th>Checks</th>
                </tr>
              </thead>
              <tbody>
                {data.projects.map((p) => (
                  <tr key={p.id}>
                    <td>{p.code}</td>
                    <td>
                      <Link className="link" href={`/projects/${p.id}`}>
                        {p.name}
                      </Link>{" "}
                      {p.is_synthetic && <Badge>synthetic</Badge>}
                    </td>
                    <td>{p.stage_label}</td>
                    <td className="r num">{num(p.power_mw)}</td>
                    <td className="r num">{usd(p.capital_deployed)}</td>
                    <td className="r num">{pct(p.probability_of_cod, 0)}</td>
                    <td className={`r num ${p.project_npv !== null && p.project_npv < 0 ? "text-neg" : ""}`}>
                      {usd(p.project_npv)}
                    </td>
                    <td
                      className={`r num ${p.risk_adjusted_npv !== null && p.risk_adjusted_npv < 0 ? "text-neg" : ""}`}
                    >
                      {usd(p.risk_adjusted_npv)}
                    </td>
                    <td className="r num">{mult(p.min_annual_dscr)}</td>
                    <td>
                      {p.checks_passed === null ? (
                        "-"
                      ) : p.checks_passed ? (
                        <Badge kind="pos">pass</Badge>
                      ) : (
                        <Badge kind="neg">fail</Badge>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Section>
        </>
      )}
    </div>
  );
}
