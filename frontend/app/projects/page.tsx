"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
  type SortingState,
} from "@tanstack/react-table";
import { post, type ProjectRow } from "@/lib/api";
import { mult, num, pct, usd } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Badge, ErrorBox, PageHeader, Section } from "@/components/ui";

const h = createColumnHelper<ProjectRow>();
const money = (k: keyof ProjectRow, header: string) =>
  h.accessor(k, { header, cell: (c) => usd(c.getValue() as number | null), meta: { right: true } });

type Stage = { key: string; label: string };

export default function ProjectsPage() {
  const { data, error, reload } = useApi<ProjectRow[]>("/projects");
  const { data: stages } = useApi<Stage[]>("/stages");
  const [sorting, setSorting] = useState<SortingState>([]);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [showNew, setShowNew] = useState(false);
  const [formError, setFormError] = useState<unknown>(null);

  const columns = useMemo(
    () => [
      h.display({
        id: "select",
        header: "",
        cell: (c) => (
          <input
            type="checkbox"
            aria-label={`Select ${c.row.original.code} for comparison`}
            checked={selected.has(c.row.original.id)}
            onChange={(e) => {
              const s = new Set(selected);
              if (e.target.checked) s.add(c.row.original.id);
              else s.delete(c.row.original.id);
              setSelected(s);
            }}
          />
        ),
      }),
      h.accessor("code", { header: "Code" }),
      h.accessor("name", {
        header: "Project",
        cell: (c) => (
          <span>
            <Link className="link" href={`/projects/${c.row.original.id}`}>
              {c.getValue()}
            </Link>{" "}
            {c.row.original.is_synthetic && <Badge>synthetic</Badge>}
          </span>
        ),
      }),
      h.accessor("stage_label", { header: "Stage" }),
      h.accessor("queue_status", { header: "Queue status", cell: (c) => c.getValue() ?? "-" }),
      h.accessor("power_mw", { header: "MW", cell: (c) => num(c.getValue()), meta: { right: true } }),
      h.accessor("energy_mwh", { header: "MWh", cell: (c) => num(c.getValue()), meta: { right: true } }),
      h.accessor("duration_hours", {
        header: "Hours",
        cell: (c) => num(c.getValue(), 1),
        meta: { right: true },
      }),
      h.accessor("expected_cod", { header: "Expected COD", cell: (c) => c.getValue() ?? "-" }),
      money("capital_deployed", "Deployed"),
      money("remaining_development_spend", "Remaining dev"),
      money("loss_if_withdrawn_today", "Loss if withdrawn"),
      h.accessor("probability_of_cod", {
        header: "P(COD) input",
        cell: (c) => pct(c.getValue(), 0),
        meta: { right: true },
      }),
      money("senior_debt", "Debt capacity"),
      h.accessor("min_annual_dscr", {
        header: "Min DSCR",
        cell: (c) => mult(c.getValue()),
        meta: { right: true },
      }),
      h.accessor("project_irr", {
        header: "Project IRR",
        cell: (c) => pct(c.getValue()),
        meta: { right: true },
      }),
      h.accessor("equity_irr", {
        header: "Equity IRR",
        cell: (c) => pct(c.getValue()),
        meta: { right: true },
      }),
      money("project_npv", "Project NPV"),
      money("risk_adjusted_npv", "Risk-adj. NPV"),
    ],
    [selected],
  );

  // eslint-disable-next-line react-hooks/incompatible-library
  const table = useReactTable({
    data: data ?? [],
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  async function create(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    try {
      await post("/projects", {
        code: f.get("code"),
        name: f.get("name"),
        developer: f.get("developer") || null,
        market: f.get("market") || null,
        state: f.get("state") || null,
        county: f.get("county") || null,
        power_mw: Number(f.get("power_mw")),
        energy_mwh: Number(f.get("energy_mwh")),
        stage: f.get("stage"),
      });
      setShowNew(false);
      setFormError(null);
      await reload();
    } catch (err) {
      setFormError(err);
    }
  }

  const ids = [...selected].join(",");
  return (
    <div className="animate-fadeIn">
      <PageHeader
        title="Project Portfolio"
        subtitle="Latest model version per project. Click a column header to sort; select rows to compare."
        actions={
          <>
            <a className="btn" href={`/api/portfolio/comparison.csv${ids ? `?ids=${ids}` : ""}`}>
              Export {selected.size ? `${selected.size} selected` : "all"} (CSV)
            </a>
            <button className="btn btn-primary" onClick={() => setShowNew(!showNew)}>
              New project
            </button>
          </>
        }
      />
      <ErrorBox error={error} />
      {showNew && (
        <div className="animate-scaleIn">
        <Section title="Create project">
          <ErrorBox error={formError} />
          <form onSubmit={create} className="grid grid-cols-2 md:grid-cols-5 gap-3 items-end">
            {[
              ["code", "Project code", "text", true],
              ["name", "Project name", "text", true],
              ["developer", "Developer", "text", false],
              ["market", "Market / ISO", "text", false],
              ["state", "State", "text", false],
              ["county", "County", "text", false],
              ["power_mw", "Power (MW)", "number", true],
              ["energy_mwh", "Energy (MWh)", "number", true],
            ].map(([k, l, t, req]) => (
              <label key={k as string}>
                <span className="label">{l as string}</span>
                <input
                  className="input"
                  name={k as string}
                  type={t as string}
                  step="any"
                  required={req as boolean}
                />
              </label>
            ))}
            <label>
              <span className="label">Development stage</span>
              <select className="input" name="stage" defaultValue="origination">
                {stages?.map((s) => (
                  <option key={s.key} value={s.key}>
                    {s.label}
                  </option>
                ))}
                <option value="withdrawn">Withdrawn</option>
              </select>
            </label>
            <button className="btn btn-primary" type="submit">
              Create
            </button>
          </form>
          <p className="text-[11px] text-muted mt-2">
            New projects are labelled as user input. Add a financial model on the Project Underwriting page.
          </p>
        </Section>
        </div>
      )}
      <div className="overflow-x-auto border border-line ">
        <table className="data">
          <thead>
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {hg.headers.map((hd) => (
                  <th
                    key={hd.id}
                    className={
                      (hd.column.columnDef.meta as { right?: boolean } | undefined)?.right ? "r" : ""
                    }
                    onClick={hd.column.getToggleSortingHandler()}
                    style={{ cursor: hd.column.getCanSort() ? "pointer" : undefined }}
                    aria-sort={
                      hd.column.getIsSorted() === "asc"
                        ? "ascending"
                        : hd.column.getIsSorted() === "desc"
                          ? "descending"
                          : "none"
                    }
                  >
                    {flexRender(hd.column.columnDef.header, hd.getContext())}
                    {{ asc: " ▲", desc: " ▼" }[hd.column.getIsSorted() as string] ?? ""}
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.map((r) => (
              <tr key={r.id}>
                {r.getVisibleCells().map((c) => (
                  <td
                    key={c.id}
                    className={
                      (c.column.columnDef.meta as { right?: boolean } | undefined)?.right ? "r num" : ""
                    }
                  >
                    {flexRender(c.column.columnDef.cell, c.getContext())}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-[11px] text-muted mt-2">
        P(COD) is a user or demo input used in the risk-adjusted valuation. Historical queue baselines arrive
        with the Interconnection Risk module.
      </p>
    </div>
  );
}
