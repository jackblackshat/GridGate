"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api, post, type ModelResult, type ProjectRow } from "@/lib/api";
import { mult, pct, usd } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { ResultsView } from "@/components/ResultsView";
import { ErrorBox, PageHeader, Section, SyntheticBanner } from "@/components/ui";
import { BackButton } from "@/components/BackButton";

type Assumptions = Record<string, Record<string, unknown>>;
type Version = {
  id: number;
  version: number;
  label: string;
  change_note: string | null;
  created_at: string;
  summary: ModelResult["summary"] | null;
};

// Core editable fields. Percentages are stored as fractions and edited as %.
type Field = {
  path: string;
  label: string;
  kind: "num" | "pct" | "int" | "date" | "select";
  options?: string[];
};
const GROUPS: { title: string; fields: Field[] }[] = [
  {
    title: "Schedule",
    fields: [
      { path: "schedule.valuation_date", label: "Valuation date (1st of month)", kind: "date" },
      { path: "schedule.development_months_remaining", label: "Development months to NTP", kind: "int" },
      {
        path: "schedule.development_delay_months",
        label: "Interconnection / development delay (months)",
        kind: "int",
      },
      { path: "schedule.construction_months", label: "Construction months", kind: "int" },
      { path: "schedule.operating_life_years", label: "Operating life (years)", kind: "int" },
    ],
  },
  {
    title: "Capex & development",
    fields: [
      { path: "construction.epc_price", label: "EPC price (USD)", kind: "num" },
      { path: "construction.interconnection_upgrades", label: "Interconnection upgrades (USD)", kind: "num" },
      { path: "construction.owner_costs", label: "Owner's costs (USD)", kind: "num" },
      { path: "construction.contingency_pct_of_epc", label: "Contingency (% EPC)", kind: "pct" },
      { path: "construction.overrun_pct", label: "Cost overrun", kind: "pct" },
      { path: "development.spend_to_date", label: "Dev spend to date - sunk (USD)", kind: "num" },
      { path: "development.remaining_spend", label: "Remaining dev spend (USD)", kind: "num" },
      { path: "development.recoverable_deposits", label: "Recoverable deposits (USD)", kind: "num" },
      {
        path: "development.carry_cost_per_delay_month",
        label: "Carry cost per delay month (USD)",
        kind: "num",
      },
    ],
  },
  {
    title: "Revenue",
    fields: [
      { path: "revenue.contracted_share", label: "Contracted share", kind: "pct" },
      { path: "revenue.toll_price_per_kw_month", label: "Toll price ($/kW-month)", kind: "num" },
      { path: "revenue.contract_tenor_years", label: "Contract tenor (years)", kind: "int" },
      { path: "revenue.merchant_revenue_per_kw_year", label: "Net merchant revenue ($/kW-yr)", kind: "num" },
      { path: "revenue.merchant_escalation", label: "Merchant escalation", kind: "pct" },
      { path: "revenue.merchant_haircut", label: "Merchant haircut", kind: "pct" },
    ],
  },
  {
    title: "Operations",
    fields: [
      { path: "technical.availability", label: "Availability", kind: "pct" },
      {
        path: "technical.augmentation_mode",
        label: "Augmentation",
        kind: "select",
        options: ["included_in_fixed_om", "explicit_capex", "none"],
      },
      { path: "technical.augmentation_cost_per_kwh", label: "Augmentation cost ($/kWh)", kind: "num" },
      { path: "opex.fixed_om_per_kw_year", label: "Fixed O&M ($/kW-yr)", kind: "num" },
      { path: "opex.escalation_rate", label: "Opex escalation", kind: "pct" },
    ],
  },
  {
    title: "Financing",
    fields: [
      { path: "financing.debt_enabled", label: "Debt enabled", kind: "select", options: ["true", "false"] },
      { path: "financing.interest_rate", label: "Interest rate", kind: "pct" },
      { path: "financing.tenor_years", label: "Debt tenor (years)", kind: "int" },
      {
        path: "financing.amortization",
        label: "Amortization",
        kind: "select",
        options: ["sculpted", "level"],
      },
      { path: "financing.target_dscr", label: "Target DSCR (x)", kind: "num" },
      { path: "financing.min_llcr", label: "Minimum LLCR (x)", kind: "num" },
      { path: "financing.max_ltc", label: "Max loan-to-cost", kind: "pct" },
      { path: "financing.dsra_months", label: "DSRA (months of DS)", kind: "int" },
    ],
  },
  {
    title: "Valuation",
    fields: [
      { path: "valuation.project_discount_rate", label: "Project discount rate", kind: "pct" },
      { path: "valuation.equity_discount_rate", label: "Equity discount rate", kind: "pct" },
      { path: "valuation.acquisition_hurdle_rate", label: "Acquisition hurdle", kind: "pct" },
      { path: "valuation.probability_of_cod", label: "Probability of COD (input)", kind: "pct" },
    ],
  },
];

function getPath(a: Assumptions, path: string): unknown {
  const [g, k] = path.split(".");
  return a[g]?.[k];
}
function setPath(a: Assumptions, path: string, v: unknown): Assumptions {
  const [g, k] = path.split(".");
  return { ...a, [g]: { ...a[g], [k]: v } };
}

export default function UnderwritingPage() {
  return (
    <Suspense fallback={<p className="text-muted">Loading…</p>}>
      <Underwriting />
    </Suspense>
  );
}

function Underwriting() {
  const params = useSearchParams();
  const { data: projects } = useApi<ProjectRow[]>("/projects");
  const [projectId, setProjectId] = useState<number | null>(
    params.get("project") ? Number(params.get("project")) : null,
  );
  const versions = useApi<Version[]>(projectId ? `/projects/${projectId}/model-versions` : null);
  const [versionId, setVersionId] = useState<number | null>(null);
  const [base, setBase] = useState<Assumptions | null>(null);
  const [edit, setEdit] = useState<Assumptions | null>(null);
  const [result, setResult] = useState<ModelResult | null>(null);
  const [resultLabel, setResultLabel] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [saveLabel, setSaveLabel] = useState("");
  const [note, setNote] = useState("");

  const project = projects?.find((p) => p.id === projectId);

  useEffect(() => {
    if (!projectId || !versions.data) return;
    const latest = versions.data[versions.data.length - 1];
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setVersionId(latest ? latest.id : null);
    if (!latest) {
      api<Assumptions>(`/projects/${projectId}/assumptions-template`).then((t) => {
        setBase(t);
        setEdit(t);
        setResult(null);
      });
    }
  }, [projectId, versions.data]);

  useEffect(() => {
    if (!versionId) return;
    Promise.all([
      api<{ assumptions: Assumptions }>(`/model-versions/${versionId}`),
      api<ModelResult>(`/model-versions/${versionId}/results?include_monthly=false`),
    ])
      .then(([v, r]) => {
        setBase(v.assumptions);
        setEdit(v.assumptions);
        setResult(r);
        setResultLabel("Saved run");
        setError(null);
      })
      .catch(setError);
  }, [versionId]);

  const changed =
    base && edit
      ? GROUPS.flatMap((g) => g.fields).filter((f) => getPath(base, f.path) !== getPath(edit, f.path))
      : [];

  async function runUnsaved() {
    if (!projectId || !edit) return;
    setBusy(true);
    try {
      // Validated and calculated by the backend engine; nothing is persisted.
      const r = await post<ModelResult>(`/model-versions/preview`, { assumptions: edit });
      setResult(r);
      setResultLabel("Unsaved preview");
      setError(null);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    if (!projectId || !edit) return;
    setBusy(true);
    try {
      const r = await post<{ id: number }>(`/projects/${projectId}/model-versions`, {
        label: saveLabel || `Edit ${new Date().toISOString().slice(0, 16)}`,
        change_note: note || null,
        assumptions: edit,
      });
      await versions.reload();
      setVersionId(r.id);
      setSaveLabel("");
      setNote("");
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="animate-fadeIn">
      {projectId && (
        <BackButton label={`Back to Project`} href={`/projects/${projectId}`} />
      )}
      <PageHeader
        title="Project Underwriting"
        subtitle="Edit core assumptions, preview on the backend engine, save as a new immutable model version, export the workbook."
        actions={
          versionId ? (
            <a className="btn" href={`/api/model-versions/${versionId}/export.xlsx`}>
              Export Excel model (saved version)
            </a>
          ) : null
        }
      />
      <div className="flex flex-wrap gap-3 items-end mb-4">
        <label className="w-80">
          <span className="label">Project</span>
          <select
            className="input"
            value={projectId ?? ""}
            onChange={(e) => setProjectId(Number(e.target.value) || null)}
          >
            <option value="">Select a project…</option>
            {projects?.map((p) => (
              <option key={p.id} value={p.id}>
                {p.code} · {p.name}
              </option>
            ))}
          </select>
        </label>
        <label className="w-72">
          <span className="label">Model version</span>
          <select
            className="input"
            value={versionId ?? ""}
            onChange={(e) => setVersionId(Number(e.target.value) || null)}
            disabled={!versions.data?.length}
          >
            {!versions.data?.length && <option value="">No saved versions - using template</option>}
            {versions.data?.map((v) => (
              <option key={v.id} value={v.id}>
                v{v.version} · {v.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      {project?.is_synthetic && <SyntheticBanner label={project.data_label} />}
      <ErrorBox error={error} />
      {edit && (
        <div className="grid grid-cols-1 xl:grid-cols-[360px_minmax(0,1fr)] gap-4">
          <div>
            {!versions.data?.length && (
              <div className="notice-warn">
                Starting from the GridGate template. Values are illustrative placeholders; ATB-derived
                methodology values carry NLR 2025 ATB provenance. Replace with project evidence before relying
                on results.
              </div>
            )}
            {GROUPS.map((g) => (
              <Section key={g.title} title={g.title}>
                <div className="grid grid-cols-2 gap-2">
                  {g.fields.map((f) => (
                    <FieldInput
                      key={f.path}
                      f={f}
                      value={getPath(edit, f.path)}
                      changed={changed.includes(f)}
                      onChange={(v) => setEdit(setPath(edit, f.path, v))}
                    />
                  ))}
                </div>
              </Section>
            ))}
            <Section title="Run and save">
              <p className="text-[11px] text-muted mb-2">
                {changed.length} field(s) changed from the selected version. Every saved version records a
                field-level change log in the audit trail.
              </p>
              <div className="flex gap-2 mb-2">
                <button className="btn" disabled={busy} onClick={runUnsaved}>
                  Preview (unsaved)
                </button>
                <button
                  className="btn"
                  disabled={busy || !changed.length}
                  onClick={() => base && setEdit(base)}
                >
                  Reset edits
                </button>
              </div>
              <input
                className="input mb-2"
                placeholder="Version label (e.g. Downside capex +10%)"
                value={saveLabel}
                onChange={(e) => setSaveLabel(e.target.value)}
              />
              <input
                className="input mb-2"
                placeholder="Change note / rationale"
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
              <button className="btn btn-primary" disabled={busy || !projectId} onClick={save}>
                Save as new version and run
              </button>
            </Section>
          </div>
          <div className="min-w-0">
            {versions.data && versions.data.length > 1 && <VersionCompare versions={versions.data} />}
            {result && (
              <>
                <div className="text-xs text-muted mb-2">
                  Showing: <strong>{resultLabel}</strong>
                </div>
                <ResultsView r={result} />
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function FieldInput({
  f,
  value,
  onChange,
  changed,
}: {
  f: Field;
  value: unknown;
  onChange: (v: unknown) => void;
  changed: boolean;
}) {
  const cls = `input ${changed ? "input-changed" : ""}`;
  if (f.kind === "select")
    return (
      <label>
        <span className="label">{f.label}</span>
        <select
          className={cls}
          value={String(value)}
          onChange={(e) => onChange(f.options?.includes("true") ? e.target.value === "true" : e.target.value)}
        >
          {f.options?.map((o) => (
            <option key={o}>{o}</option>
          ))}
        </select>
      </label>
    );
  if (f.kind === "date")
    return (
      <label>
        <span className="label">{f.label}</span>
        <input
          className={cls}
          type="date"
          value={String(value ?? "")}
          onChange={(e) => onChange(e.target.value)}
        />
      </label>
    );
  const shown = f.kind === "pct" ? Number(value ?? 0) * 100 : Number(value ?? 0);
  return (
    <label>
      <span className="label">
        {f.label}
        {f.kind === "pct" ? " (%)" : ""}
      </span>
      <input
        className={`${cls} num`}
        type="number"
        step="any"
        value={Number.isFinite(shown) ? Number(shown.toFixed(6)) : ""}
        onChange={(e) => {
          const n = Number(e.target.value);
          onChange(f.kind === "pct" ? n / 100 : f.kind === "int" ? Math.round(n) : n);
        }}
      />
    </label>
  );
}

function VersionCompare({ versions }: { versions: Version[] }) {
  const rows: [string, (s: ModelResult["summary"]) => string][] = [
    ["COD", (s) => s.cod_date],
    ["Senior debt", (s) => usd(s.senior_debt)],
    ["Min DSCR", (s) => mult(s.min_annual_dscr)],
    ["LLCR", (s) => mult(s.llcr_at_cod)],
    ["Project IRR", (s) => pct(s.project_irr)],
    ["Project NPV", (s) => usd(s.project_npv)],
    ["Equity IRR", (s) => pct(s.equity_irr)],
    ["Equity NPV", (s) => usd(s.equity_npv)],
  ];
  return (
    <Section title="Compare model versions">
      <div className="overflow-x-auto">
        <table className="data">
          <thead>
            <tr>
              <th>Metric</th>
              {versions.map((v) => (
                <th key={v.id} className="r" title={v.change_note ?? ""}>
                  v{v.version} {v.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(([k, fmt]) => (
              <tr key={k}>
                <td>{k}</td>
                {versions.map((v) => (
                  <td key={v.id} className="r num">
                    {v.summary ? fmt(v.summary) : "not run"}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Section>
  );
}
