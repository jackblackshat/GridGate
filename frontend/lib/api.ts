// Thin client for the GridGate FastAPI backend. All financial numbers come from
// the backend engine; the frontend never recomputes them.

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: unknown,
  ) {
    super(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, body?.detail ?? body ?? res.statusText);
  return body as T;
}

export const post = <T>(path: string, body?: unknown) =>
  api<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export type ProjectRow = {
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
  expected_cod: string | null;
  is_synthetic: boolean;
  data_label: string | null;
  capital_deployed: number;
  remaining_development_spend: number;
  loss_if_withdrawn_today: number;
  model_version: number | null;
  model_version_id: number | null;
  checks_passed: boolean | null;
  senior_debt: number | null;
  min_annual_dscr: number | null;
  llcr_at_cod: number | null;
  project_irr: number | null;
  project_npv: number | null;
  equity_irr: number | null;
  equity_npv: number | null;
  probability_of_cod: number | null;
  risk_adjusted_npv: number | null;
};

export type Check = {
  name: string;
  passed: boolean;
  difference: number;
  tolerance: number;
  description: string;
};

export type ModelResult = {
  metadata: Record<string, string>;
  summary: Record<string, unknown> & {
    senior_debt: number;
    total_uses: number;
    binding_debt_constraint: string;
    debt_capacity_by_constraint: Record<string, number | null>;
    min_annual_dscr: number | null;
    avg_annual_dscr: number | null;
    llcr_at_cod: number | null;
    plcr_at_cod: number | null;
    project_irr: number | null;
    project_npv: number;
    equity_irr: number | null;
    equity_npv: number;
    equity_moic: number | null;
    cod_date: string;
    return_basis: string;
  };
  sources: Record<string, number>;
  uses: Record<string, number>;
  annual_dscr: { operating_year: number; cfads: number; debt_service: number; dscr: number }[];
  valuation: Record<string, number | string | null>;
  warnings: string[];
  checks: Check[];
  arrays?: Record<string, (number | string | null)[]>;
  model_version?: { id: number; version: number; label: string };
  project?: { id: number; name: string; is_synthetic: boolean; data_label: string | null };
};
