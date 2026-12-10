// Display formatting only. No financial calculation happens here.

const NA = "n/a";

export function usd(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || Number.isNaN(v)) return NA;
  const abs = Math.abs(v);
  const sign = v < 0 ? "-" : "";
  if (abs >= 1e9) return `${sign}$${(abs / 1e9).toFixed(digits)}bn`;
  if (abs >= 1e6) return `${sign}$${(abs / 1e6).toFixed(digits)}m`;
  if (abs >= 1e3) return `${sign}$${(abs / 1e3).toFixed(0)}k`;
  return `${sign}$${abs.toFixed(0)}`;
}

export function pct(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || Number.isNaN(v)) return NA;
  return `${(v * 100).toFixed(digits)}%`;
}

export function mult(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return NA;
  return `${v.toFixed(digits)}x`;
}

export function num(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined || Number.isNaN(v)) return NA;
  return v.toLocaleString("en-US", { maximumFractionDigits: digits, minimumFractionDigits: digits });
}

export function tone(v: number | null | undefined): string {
  if (v === null || v === undefined) return "text-muted";
  return v < 0 ? "text-neg" : "";
}

export const label = (k: string) =>
  k.replace(/_/g, " ").replace(/\b(dscr|llcr|ltc|irr|npv|idc|dsra|cod|ntp|moic)\b/gi, (m) => m.toUpperCase());
