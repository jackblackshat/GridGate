"use client";

import Link from "next/link";
import type { ProjectRow } from "@/lib/api";
import { pct, usd } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Badge, ErrorBox, PageHeader, Section } from "@/components/ui";

export default function DevelopmentFinancePage() {
  const { data, error } = useApi<ProjectRow[]>("/projects");
  const active = (data ?? []).filter((p) => p.stage !== "withdrawn");
  return (
    <div className="animate-fadeIn">
      <PageHeader
        title="Development Finance"
        subtitle="Development capital deployed, remaining and at risk, from each project's cost ledger and latest model."
      />
      <ErrorBox error={error} />
      <Section title="Development capital by project">
        <table className="data">
          <thead>
            <tr>
              <th>Project</th>
              <th>Stage</th>
              <th className="r">Deployed (sunk)</th>
              <th className="r">Remaining (committed + planned)</th>
              <th className="r">Loss if withdrawn today</th>
              <th className="r">P(COD) input</th>
              <th className="r">Risk-adj. NPV</th>
              <th className="r">Risk-adj. NPV / remaining dev $</th>
            </tr>
          </thead>
          <tbody>
            {active.map((p) => (
              <tr key={p.id}>
                <td>
                  <Link className="link" href={`/projects/${p.id}`}>
                    {p.code} {p.name}
                  </Link>{" "}
                  {p.is_synthetic && <Badge>synthetic</Badge>}
                </td>
                <td>{p.stage_label}</td>
                <td className="r num">{usd(p.capital_deployed, 2)}</td>
                <td className="r num">{usd(p.remaining_development_spend, 2)}</td>
                <td className="r num text-warn">{usd(p.loss_if_withdrawn_today, 2)}</td>
                <td className="r num">{pct(p.probability_of_cod, 0)}</td>
                <td className={`r num ${(p.risk_adjusted_npv ?? 0) < 0 ? "text-neg" : ""}`}>
                  {usd(p.risk_adjusted_npv)}
                </td>
                <td className="r num">
                  {p.remaining_development_spend > 0 && p.risk_adjusted_npv !== null
                    ? `${(p.risk_adjusted_npv / p.remaining_development_spend).toFixed(1)}x`
                    : "n/a"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="text-[11px] text-muted mt-2">
          The last column divides two backend values (risk-adjusted NPV per remaining development dollar) and
          is shown for ranking only. Constrained capital allocation arrives with the Portfolio Allocation
          module.
        </p>
      </Section>
    </div>
  );
}
