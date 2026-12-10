"use client";

import Link from "next/link";
import { use, useState } from "react";
import { api, post, type ModelResult } from "@/lib/api";
import { label, mult, num, pct, usd } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { ResultsView } from "@/components/ResultsView";
import { ScenarioPanel } from "@/components/ScenarioPanel";
import { Badge, ErrorBox, Kpi, PageHeader, Planned, Section, SyntheticBanner } from "@/components/ui";
import { BackButton } from "@/components/BackButton";

type Detail = {
  id: number;
  code: string;
  name: string;
  developer: string | null;
  market: string | null;
  state: string | null;
  county: string | null;
  power_mw: number;
  energy_mwh: number;
  duration_hours: number;
  stage: string;
  stage_label: string;
  queue_status: string | null;
  queue_id: string | null;
  expected_cod: string | null;
  is_synthetic: boolean;
  data_label: string | null;
  notes: string | null;
  model_version_id: number | null;
  model_version: number | null;
  capital_at_risk: Record<string, number | string | null>;
  model_versions: { id: number; version: number; label: string; created_at: string; runs: number }[];
};
type Cost = {
  id: number;
  category: string;
  description: string;
  estimated_amount: number;
  actual_amount: number | null;
  status: string;
  refundable: boolean;
  milestone: string | null;
  payment_date: string | null;
  source: string | null;
};
type Milestone = {
  id: number;
  stage: string;
  label: string;
  status: string;
  planned_date: string | null;
  actual_date: string | null;
};
type Audit = { id: number; at: string; entity: string; action: string; detail: unknown };

const TABS = [
  "Overview",
  "Grid",
  "Development",
  "Financials",
  "Credit",
  "Risk",
  "Documents",
  "History",
] as const;

export default function ProjectPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [tab, setTab] = useState<(typeof TABS)[number]>("Overview");
  const { data: p, error, reload } = useApi<Detail>(`/projects/${id}`);
  const mvId = p?.model_version_id;
  const { data: r } = useApi<ModelResult>(
    mvId ? `/model-versions/${mvId}/results?include_monthly=false` : null,
  );
  const car = p?.capital_at_risk;

  return (
    <div className="animate-fadeIn">
      <BackButton label="Back to Projects" href="/projects" />
      <PageHeader
        title={p ? `${p.code} · ${p.name}` : "Project"}
        subtitle={
          p ? `${p.stage_label} · ${p.market ?? "market n/a"} · ${p.county ?? ""} ${p.state ?? ""}` : ""
        }
        actions={
          mvId ? (
            <>
              <a className="btn" href={`/api/model-versions/${mvId}/export.xlsx`}>
                Export Excel model
              </a>
              <Link className="btn btn-primary" href={`/underwriting?project=${id}`}>
                Underwrite
              </Link>
            </>
          ) : (
            <Link className="btn btn-primary" href={`/underwriting?project=${id}`}>
              Add financial model
            </Link>
          )
        }
      />
      <ErrorBox error={error} />
      {p?.is_synthetic && <SyntheticBanner label={p.data_label} />}
      {p && (
        <div className="figures grid-cols-[repeat(auto-fit,minmax(122px,1fr))]">
          <Kpi label="Power" value={`${num(p.power_mw)} MW`} />
          <Kpi label="Energy" value={`${num(p.energy_mwh)} MWh`} />
          <Kpi label="Duration" value={`${num(p.duration_hours, 1)} h`} />
          <Kpi label="Market" value={p.market ?? "n/a"} />
          <Kpi label="Queue status" value={p.queue_status ?? "n/a"} note={p.queue_id ?? undefined} />
          <Kpi label="Expected COD" value={p.expected_cod ?? "n/a"} note="from latest model run" />
          <Kpi label="Remaining dev capital" value={usd(car?.remaining_development_spend as number)} />
          <Kpi
            label="Capital at risk"
            value={usd(car?.loss_if_withdrawn_today as number)}
            tone="text-warn"
            explain={<p>{String(car?.basis ?? "")}</p>}
          />
          <Kpi label="Latest model" value={p.model_version ? `v${p.model_version}` : "none"} />
        </div>
      )}
      <div className="flex gap-1 border-b border-navy mb-4" role="tablist">
        {TABS.map((t) => (
          <button
            key={t}
            role="tab"
            aria-selected={tab === t}
            className={`px-3 py-1.5 text-[13px] -mb-px border-b-2 ${tab === t ? "border-lime text-navy font-semibold" : "border-transparent text-muted"}`}
            onClick={() => setTab(t)}
          >
            {t}
          </button>
        ))}
      </div>
      {p && tab === "Overview" && <OverviewTab p={p} />}
      {tab === "Grid" && (
        <Planned title="Grid and queue context" phase="Phase 2-3">
          <p>
            Will show the project&apos;s queue record and comparable historical requests from an imported LBNL
            Queued Up dataset (CC BY 4.0), with dataset vintage and cohort definitions.
          </p>
        </Planned>
      )}
      {p && tab === "Development" && <DevelopmentTab id={id} car={car} onChange={reload} />}
      {tab === "Financials" &&
        (r ? <ResultsView r={r} /> : <p className="text-muted">No financial model yet.</p>)}
      {tab === "Credit" && (r ? <CreditTab r={r} /> : <p className="text-muted">No financial model yet.</p>)}
      {tab === "Risk" &&
        (mvId ? <ScenarioPanel modelId={mvId} /> : <p className="text-muted">No financial model yet.</p>)}
      {tab === "Documents" && (
        <Planned title="Document register" phase="Phase 3">
          <p>
            Metadata-only register of interconnection studies, agreements, permits and contracts, recording
            whether each exists and whether its assumptions were reviewed. Documents never leave the local
            environment.
          </p>
        </Planned>
      )}
      {p && tab === "History" && <HistoryTab id={id} p={p} />}
    </div>
  );
}

function OverviewTab({ p }: { p: Detail }) {
  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
      <Section title="Project facts">
        <table className="data">
          <tbody>
            {(
              [
                ["Developer", p.developer],
                ["Market / ISO", p.market],
                ["Location", `${p.county ?? ""}, ${p.state ?? ""}`],
                ["Queue ID", p.queue_id],
                ["Development stage", p.stage_label],
                ["Data label", p.data_label],
                ["Notes", p.notes],
              ] as const
            ).map(([k, v]) => (
              <tr key={k}>
                <td className="text-muted">{k}</td>
                <td>{v ?? "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>
      <Section title="Development capital position">
        <table className="data">
          <tbody>
            {Object.entries(p.capital_at_risk)
              .filter(([k]) => k !== "basis")
              .map(([k, v]) => (
                <tr key={k}>
                  <td>{label(k)}</td>
                  <td className="r num">{typeof v === "number" ? usd(v, 2) : (v ?? "-")}</td>
                </tr>
              ))}
          </tbody>
        </table>
        <p className="text-[11px] text-muted mt-2">{String(p.capital_at_risk.basis)}</p>
      </Section>
    </div>
  );
}

function DevelopmentTab({
  id,
  car,
  onChange,
}: {
  id: string;
  car?: Record<string, unknown>;
  onChange: () => void;
}) {
  const costs = useApi<Cost[]>(`/projects/${id}/costs`);
  const ms = useApi<Milestone[]>(`/projects/${id}/milestones`);
  const [err, setErr] = useState<unknown>(null);
  async function addCost(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    try {
      await post(`/projects/${id}/costs`, {
        category: f.get("category"),
        description: f.get("description"),
        estimated_amount: Number(f.get("estimated_amount")),
        actual_amount: f.get("status") === "incurred" ? Number(f.get("estimated_amount")) : null,
        status: f.get("status"),
        refundable: f.get("refundable") === "on",
        payment_date: f.get("payment_date") || null,
        source: "User input",
      });
      (e.target as HTMLFormElement).reset();
      setErr(null);
      await costs.reload();
      onChange();
    } catch (x) {
      setErr(x);
    }
  }
  async function setStatus(m: Milestone, status: string) {
    await api(`/projects/${id}/milestones/${m.id}`, {
      method: "PATCH",
      body: JSON.stringify({
        status,
        actual_date: status === "complete" ? new Date().toISOString().slice(0, 10) : null,
      }),
    });
    await ms.reload();
    onChange();
  }
  return (
    <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
      <div className="xl:col-span-2">
        <Section
          title="Development cost ledger"
          right={
            <span className="text-[11px] text-muted">
              Next milestone capital: {usd(car?.capital_to_next_milestone as number)}
            </span>
          }
        >
          <ErrorBox error={err} />
          <table className="data">
            <thead>
              <tr>
                <th>Category</th>
                <th>Description</th>
                <th>Status</th>
                <th>Milestone</th>
                <th className="r">Amount</th>
                <th>Refundable</th>
                <th>Source</th>
              </tr>
            </thead>
            <tbody>
              {costs.data?.map((c) => (
                <tr key={c.id}>
                  <td>{c.category}</td>
                  <td>{c.description}</td>
                  <td>
                    <Badge
                      kind={
                        c.status === "incurred" ? "neutral" : c.status === "committed" ? "warn" : "neutral"
                      }
                    >
                      {c.status}
                    </Badge>
                  </td>
                  <td>{c.milestone ? label(c.milestone) : "-"}</td>
                  <td className="r num">{usd(c.actual_amount ?? c.estimated_amount, 2)}</td>
                  <td>{c.refundable ? "yes" : "no"}</td>
                  <td className="text-muted">{c.source ?? "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <form onSubmit={addCost} className="grid grid-cols-2 md:grid-cols-6 gap-2 items-end mt-3">
            <label>
              <span className="label">Category</span>
              <select className="input" name="category">
                {["land", "interconnection", "permitting", "engineering", "other"].map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
            </label>
            <label className="md:col-span-2">
              <span className="label">Description</span>
              <input className="input" name="description" required />
            </label>
            <label>
              <span className="label">Amount (USD)</span>
              <input className="input" name="estimated_amount" type="number" min="0" step="any" required />
            </label>
            <label>
              <span className="label">Status</span>
              <select className="input" name="status">
                <option value="incurred">incurred (sunk)</option>
                <option value="committed">committed</option>
                <option value="planned">planned</option>
              </select>
            </label>
            <div className="flex gap-2 items-center">
              <label className="flex gap-1 items-center text-xs">
                <input type="checkbox" name="refundable" /> refundable
              </label>
              <button className="btn btn-primary" type="submit">
                Add
              </button>
            </div>
          </form>
        </Section>
      </div>
      <Section title="Lifecycle milestones">
        <table className="data">
          <tbody>
            {ms.data?.map((m) => (
              <tr key={m.id}>
                <td>{m.label}</td>
                <td>
                  <Badge kind={m.status === "complete" ? "pos" : m.status === "skipped" ? "neutral" : "warn"}>
                    {m.status}
                  </Badge>
                </td>
                <td>
                  <select
                    className="input !w-auto text-xs"
                    value={m.status}
                    onChange={(e) => setStatus(m, e.target.value)}
                    aria-label={`Status for ${m.label}`}
                  >
                    <option>pending</option>
                    <option>complete</option>
                    <option>skipped</option>
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="text-[11px] text-muted mt-2">
          Stages can be skipped where a market&apos;s process differs.
        </p>
      </Section>
    </div>
  );
}

function CreditTab({ r }: { r: ModelResult }) {
  const s = r.summary;
  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
      <Section title="Debt capacity by constraint">
        <table className="data">
          <tbody>
            {Object.entries(s.debt_capacity_by_constraint).map(([k, v]) => (
              <tr key={k}>
                <td>{label(k)}</td>
                <td className="r num">{usd(v, 2)}</td>
                <td>{k === s.binding_debt_constraint && <Badge kind="warn">binding</Badge>}</td>
              </tr>
            ))}
            <tr className="font-semibold">
              <td>Senior debt (lowest)</td>
              <td className="r num">{usd(s.senior_debt, 2)}</td>
              <td />
            </tr>
          </tbody>
        </table>
        <p className="text-[11px] text-muted mt-2">
          DSCR capacity = PV at the debt rate of max(CFADS, 0) / target DSCR over the tenor (sculpted) or the
          level annuity supported by the weakest month. LLCR capacity = PV of CFADS / minimum LLCR. LTC =
          maximum loan-to-cost x total uses (solved iteratively, as uses include financing costs).
        </p>
      </Section>
      <Section title="Coverage ratios">
        <table className="data">
          <thead>
            <tr>
              <th>Op. year</th>
              <th className="r">CFADS</th>
              <th className="r">Debt service</th>
              <th className="r">DSCR</th>
            </tr>
          </thead>
          <tbody>
            {r.annual_dscr.map((d) => (
              <tr key={d.operating_year}>
                <td>{d.operating_year}</td>
                <td className="r num">{usd(d.cfads, 2)}</td>
                <td className="r num">{usd(d.debt_service, 2)}</td>
                <td className="r num">{mult(d.dscr, 3)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="text-[11px] text-muted mt-2">
          LLCR at COD {mult(s.llcr_at_cod, 3)} · minimum LLCR over tenor {mult(s.min_llcr as number, 3)} ·
          PLCR {mult(s.plcr_at_cod, 3)} · gearing {pct(s.senior_debt / s.total_uses)}. Restricted DSRA and
          lock-up balances are never counted as distributions.
        </p>
      </Section>
    </div>
  );
}

function HistoryTab({ id, p }: { id: string; p: Detail }) {
  const log = useApi<Audit[]>(`/audit-log?project_id=${id}`);
  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
      <Section title="Model versions">
        <table className="data">
          <tbody>
            {p.model_versions.map((m) => (
              <tr key={m.id}>
                <td>v{m.version}</td>
                <td>{m.label}</td>
                <td className="text-muted">{m.created_at.slice(0, 16).replace("T", " ")}</td>
                <td>
                  <a className="link" href={`/api/model-versions/${m.id}/export.xlsx`}>
                    xlsx
                  </a>{" "}
                  ·{" "}
                  <a className="link" href={`/api/model-versions/${m.id}/monthly.csv`}>
                    csv
                  </a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>
      <Section title="Activity log">
        <table className="data">
          <tbody>
            {log.data?.map((a) => (
              <tr key={a.id}>
                <td className="text-muted">{a.at.slice(0, 16).replace("T", " ")}</td>
                <td>
                  {a.entity} · {a.action}
                </td>
                <td className="text-muted text-[11px] max-w-md truncate" title={JSON.stringify(a.detail)}>
                  {a.detail ? JSON.stringify(a.detail).slice(0, 120) : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>
    </div>
  );
}
