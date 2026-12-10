"use client";

import type { ModelResult } from "@/lib/api";
import { label, mult, pct, usd } from "@/lib/format";
import { CHART, Chart } from "./Chart";
import { Badge, Kpi, Section } from "./ui";

type Annual = {
  year: number;
  revenue: number;
  opex: number;
  ebitda: number;
  cfads: number;
  debt_service: number;
  distributions: number;
  capex: number;
  dev_spend: number;
  debt_closing: number;
  dscr: number | null;
};

export function ResultsView({ r }: { r: ModelResult & { annual?: Annual[] } }) {
  const s = r.summary;
  const v = r.valuation;
  const conv = (
    <p className="text-muted">
      Basis: {s.return_basis}. Discounting: {r.metadata.discounting_convention}. Engine{" "}
      {r.metadata.engine_version}.
    </p>
  );
  const annual = r.annual ?? [];
  return (
    <div>
      {r.warnings.length > 0 && (
        <div className="notice-warn">
          {r.warnings.map((w) => (
            <div key={w}>{w}</div>
          ))}
        </div>
      )}
      <div className="figures grid-cols-[repeat(auto-fit,minmax(150px,1fr))]">
        <Kpi
          label="Senior debt capacity"
          value={usd(s.senior_debt)}
          note={`binding: ${label(s.binding_debt_constraint)}`}
          explain={
            <>
              <p>Debt equals the lowest of the constraints below. No default gearing is assumed.</p>
              {Object.entries(s.debt_capacity_by_constraint).map(([k, val]) => (
                <p key={k}>
                  {label(k)}: <span className="num">{usd(val)}</span>
                </p>
              ))}
              {conv}
            </>
          }
        />
        <Kpi
          label="Total uses"
          value={usd(s.total_uses)}
          note={`gearing ${pct(s.senior_debt / s.total_uses)}`}
        />
        <Kpi
          label="Min annual DSCR"
          value={mult(s.min_annual_dscr)}
          note={`avg ${mult(s.avg_annual_dscr)}`}
          tone={s.min_annual_dscr !== null && s.min_annual_dscr < 1.2 ? "text-warn" : ""}
          explain={
            <>
              <p>
                DSCR = CFADS / scheduled debt service (interest + principal), summed by operating year within
                the loan tenor.
              </p>
              <p>CFADS = revenue - opex - cash tax - augmentation capex.</p>
              {conv}
            </>
          }
        />
        <Kpi
          label="LLCR at COD"
          value={mult(s.llcr_at_cod)}
          note={`PLCR ${mult(s.plcr_at_cod)}`}
          explain={
            <p>
              PV of CFADS over the remaining loan life at the debt interest rate, divided by debt outstanding
              at COD.
            </p>
          }
        />
        <Kpi
          label="Project IRR"
          value={pct(s.project_irr)}
          note="unlevered, XIRR"
          explain={
            <>
              <p>
                XIRR of future unlevered cash flows: development spend, construction capex, CFADS and terminal
                value. Sunk costs excluded.
              </p>
              {s.project_irr === null && (
                <p>n/a: cash flows have no sign change (e.g. no future investment).</p>
              )}
              {conv}
            </>
          }
        />
        <Kpi
          label="Project NPV"
          value={usd(s.project_npv)}
          tone={s.project_npv < 0 ? "text-neg" : ""}
          note="at project rate"
        />
        <Kpi
          label="Equity IRR"
          value={pct(s.equity_irr)}
          note={`MOIC ${mult(s.equity_moic)}`}
          explain={
            <p>
              XIRR of equity contributions (development, construction equity, cures) and distributions after
              debt service and reserves. {s.return_basis}.
            </p>
          }
        />
        <Kpi
          label="Equity NPV"
          value={usd(s.equity_npv)}
          tone={s.equity_npv < 0 ? "text-neg" : ""}
          note="at equity rate"
        />
      </div>

      <div className="grid grid-cols-1 2xl:grid-cols-2 gap-4">
        <Section title="Annual cash flow (nominal USD)">
          <Chart
            data={[
              {
                type: "bar",
                name: "CFADS",
                x: annual.map((a) => a.year),
                y: annual.map((a) => a.cfads),
                marker: { color: CHART.navy },
              },
              {
                type: "bar",
                name: "Debt service",
                x: annual.map((a) => a.year),
                y: annual.map((a) => -a.debt_service),
                marker: { color: CHART.slate },
              },
              {
                type: "bar",
                name: "Capex + dev",
                x: annual.map((a) => a.year),
                y: annual.map((a) => -(a.capex + a.dev_spend)),
                marker: { color: CHART.steel },
              },
              {
                type: "scatter",
                mode: "lines",
                name: "Distributions",
                x: annual.map((a) => a.year),
                y: annual.map((a) => a.distributions),
                line: { color: CHART.navy, dash: "dot", width: 2 },
              },
            ]}
            layout={{ barmode: "relative" }}
          />
        </Section>
        <Section title="Annual DSCR by operating year">
          <Chart
            data={[
              {
                type: "bar",
                name: "DSCR",
                x: r.annual_dscr.map((d) => d.operating_year),
                y: r.annual_dscr.map((d) => d.dscr),
                marker: { color: CHART.steel },
              },
            ]}
            layout={{
              xaxis: { title: { text: "Operating year" } },
              yaxis: { title: { text: "x" }, rangemode: "tozero" },
            }}
          />
          {r.annual_dscr.length === 0 && <p className="text-muted">No debt in this model.</p>}
        </Section>
      </div>

      <div className="grid grid-cols-1 2xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] gap-4">
        <Section title="Sources and uses (USD)">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div>
              <div className="label mb-1">Sources</div>
              <MoneyTable rows={r.sources} />
            </div>
            <div>
              <div className="label mb-1">Uses</div>
              <MoneyTable rows={r.uses} />
            </div>
          </div>
        </Section>
        <Section title="Development-stage valuation">
          <table className="data">
            <tbody>
              {(
                [
                  ["Probability of COD (input)", pct(v.probability_of_cod as number, 0)],
                  ["NPV if COD achieved", usd(v.npv_if_cod_achieved as number)],
                  ["NPV if withdrawn", usd(v.npv_if_withdrawn as number)],
                  ["Risk-adjusted NPV", usd(v.risk_adjusted_npv as number)],
                  [
                    `Max acquisition price at ${pct(v.acquisition_hurdle_rate as number, 0)} hurdle`,
                    usd(v.max_acquisition_price_at_hurdle as number),
                  ],
                  ["Remaining development capital", usd(v.remaining_development_capital as number)],
                  [
                    "Capital loss if withdrawn (undiscounted)",
                    usd(v.capital_loss_if_withdrawn_undiscounted as number),
                  ],
                ] as const
              ).map(([k, val]) => (
                <tr key={k}>
                  <td>{k}</td>
                  <td className="r num">{val}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="text-[11px] text-muted mt-2">
            {String(v.method)}. {String(v.note)}
          </p>
        </Section>
      </div>

      <Section
        title="Model checks"
        right={
          <Badge kind={r.checks.every((c) => c.passed) ? "pos" : "neg"}>
            {r.checks.filter((c) => c.passed).length}/{r.checks.length} passed
          </Badge>
        }
      >
        <table className="data">
          <tbody>
            {r.checks.map((c) => (
              <tr key={c.name}>
                <td>{c.description}</td>
                <td className="r num">{c.difference.toExponential(2)}</td>
                <td>{c.passed ? <Badge kind="pos">pass</Badge> : <Badge kind="neg">fail</Badge>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      <Section title="Annual summary (calendar year, nominal USD)">
        <div className="overflow-x-auto">
          <table className="data">
            <thead>
              <tr>
                <th>Line</th>
                {annual.map((a) => (
                  <th key={a.year} className="r">
                    {a.year}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(
                [
                  "revenue",
                  "opex",
                  "ebitda",
                  "cfads",
                  "debt_service",
                  "distributions",
                  "debt_closing",
                ] as const
              ).map((k) => (
                <tr key={k}>
                  <td>{label(k)}</td>
                  {annual.map((a) => (
                    <td key={a.year} className="r num">
                      {usd(a[k], 1)}
                    </td>
                  ))}
                </tr>
              ))}
              <tr>
                <td>DSCR</td>
                {annual.map((a) => (
                  <td key={a.year} className="r num">
                    {mult(a.dscr)}
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      </Section>
    </div>
  );
}

function MoneyTable({ rows }: { rows: Record<string, number> }) {
  const total = Object.values(rows).reduce((a, b) => a + b, 0);
  return (
    <table className="data">
      <tbody>
        {Object.entries(rows).map(([k, val]) => (
          <tr key={k}>
            <td>{label(k)}</td>
            <td className="r num">{usd(val, 2)}</td>
          </tr>
        ))}
        <tr className="font-semibold">
          <td>Total</td>
          <td className="r num">{usd(total, 2)}</td>
        </tr>
      </tbody>
    </table>
  );
}
