"use client";

import { mult, pct, usd } from "@/lib/format";
import { post } from "@/lib/api";
import { useEffect, useState } from "react";
import { CHART, Chart } from "./Chart";
import { ErrorBox, Section } from "./ui";

type Row = Record<string, number | string | null | boolean>;
type Scen = {
  cases: Row[];
  case_definitions: Record<string, Record<string, number>>;
  delay: Row[];
  tornado_equity_npv: { input: string; base: number; favourable: number; adverse: number; swing: number }[];
  note: string;
};

export function ScenarioPanel({ modelId }: { modelId: number }) {
  const [data, setData] = useState<Scen | null>(null);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    post<Scen>(`/model-versions/${modelId}/scenarios`)
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch(setError);
  }, [modelId]);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <p className="text-muted">Running scenarios on the backend…</p>;
  const t = data.tornado_equity_npv;
  return (
    <div>
      <Section title="Cases">
        <CaseTable rows={data.cases} />
        <details className="mt-2 text-[11px] text-muted">
          <summary className="cursor-pointer">Case definitions (illustrative defaults)</summary>
          <pre className="num whitespace-pre-wrap">{JSON.stringify(data.case_definitions, null, 1)}</pre>
        </details>
      </Section>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Section title="Development delay sensitivity">
          <CaseTable rows={data.delay} extra />
          <p className="text-[11px] text-muted mt-2">
            Delay pushes NTP and COD, adds the carry cost per delay month and applies escalation to later
            spend and revenue.
          </p>
        </Section>
        <Section title="Tornado - equity NPV">
          <Chart
            height={240}
            data={[
              {
                type: "bar",
                orientation: "h",
                name: "Favourable",
                y: t.map((x) => x.input),
                x: t.map((x) => x.favourable - x.base),
                marker: { color: CHART.navy },
              },
              {
                type: "bar",
                orientation: "h",
                name: "Adverse",
                y: t.map((x) => x.input),
                x: t.map((x) => x.adverse - x.base),
                marker: { color: CHART.brick },
              },
            ]}
            layout={{
              barmode: "overlay",
              yaxis: { autorange: "reversed" },
              xaxis: { title: { text: "Change in equity NPV (USD)" } },
              legend: { orientation: "h", y: 1.12, x: 0 },
              margin: { l: 170, r: 10, t: 28, b: 40 },
            }}
          />
          <p className="text-[11px] text-muted">
            Base equity NPV {usd(t[0]?.base)}. Each bar is a full engine re-run.
          </p>
        </Section>
      </div>
      <p className="text-[11px] text-muted">{data.note}</p>
    </div>
  );
}

function CaseTable({ rows, extra }: { rows: Row[]; extra?: boolean }) {
  return (
    <div className="overflow-x-auto">
      <table className="data">
        <thead>
          <tr>
            <th>Case</th>
            <th>COD</th>
            <th className="r">Debt</th>
            <th className="r">Min DSCR</th>
            <th className="r">Project IRR</th>
            <th className="r">Project NPV</th>
            <th className="r">Equity IRR</th>
            <th className="r">Equity NPV</th>
            <th className="r">Risk-adj. NPV</th>
            {extra && <th className="r">Δ risk-adj. NPV</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={String(r.case)}>
              <td>{String(r.case)}</td>
              {r.error ? (
                <td colSpan={8} className="text-neg">
                  {String(r.error)}
                </td>
              ) : (
                <>
                  <td>{String(r.cod_date)}</td>
                  <td className="r num">{usd(r.senior_debt as number)}</td>
                  <td className="r num">{mult(r.min_annual_dscr as number)}</td>
                  <td className="r num">{pct(r.project_irr as number)}</td>
                  <td className="r num">{usd(r.project_npv as number)}</td>
                  <td className="r num">{pct(r.equity_irr as number)}</td>
                  <td className="r num">{usd(r.equity_npv as number)}</td>
                  <td className="r num">{usd(r.risk_adjusted_npv as number)}</td>
                  {extra && <td className="r num">{usd(r.risk_adjusted_npv_change as number)}</td>}
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
