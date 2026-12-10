"use client";

import { useState, type ReactNode } from "react";

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="flex items-end justify-between border-b border-navy pb-3 mb-4">
      <div>
        <h1 className="text-lg font-semibold text-navy">{title}</h1>
        {subtitle && <p className="text-muted text-xs mt-0.5">{subtitle}</p>}
      </div>
      <div className="flex gap-2">{actions}</div>
    </div>
  );
}

export function Section({
  title,
  children,
  right,
}: {
  title: string;
  children: ReactNode;
  right?: ReactNode;
}) {
  return (
    <section className="border border-line mb-4 min-w-0">
      <div className="flex items-center justify-between px-3 py-1.5 border-b border-line bg-panel">
        <h2 className="text-[11px] font-semibold uppercase tracking-wider text-navy">{title}</h2>
        {right}
      </div>
      <div className="p-3 overflow-x-auto">{children}</div>
    </section>
  );
}

/** Ruled strip of key figures. Children should be <Kpi> cells. */
export function Figures({ children, min = 150 }: { children: ReactNode; min?: number }) {
  return (
    <div className="figures" style={{ gridTemplateColumns: `repeat(auto-fit, minmax(${min}px, 1fr))` }}>
      {children}
    </div>
  );
}

export function Kpi({
  label,
  value,
  note,
  tone = "",
  explain,
}: {
  label: string;
  value: string;
  note?: string;
  tone?: string;
  explain?: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div className="px-3 py-2 min-w-0">
      <div className="flex items-center justify-between gap-2">
        <div className="label truncate">{label}</div>
        {explain && (
          <button
            className="text-[10px] text-navy underline"
            onClick={() => setOpen(!open)}
            aria-expanded={open}
          >
            {open ? "hide" : "explain"}
          </button>
        )}
      </div>
      <div className={`num text-base font-medium ${tone}`}>{value}</div>
      {note && <div className="text-[11px] text-muted truncate">{note}</div>}
      {open && <div className="mt-2 text-[11px] text-ink border-t border-line pt-2 space-y-1">{explain}</div>}
    </div>
  );
}

export function SyntheticBanner({ label }: { label?: string | null }) {
  return (
    <div className="notice flex items-center" role="note">
      <span className="tag-synthetic">SYNTHETIC</span>
      <span>
        {(label ?? "Not a real project").replace(/\.?$/, ".")} Values are illustrative only and should not be
        used as market benchmarks.
      </span>
    </div>
  );
}

export function Planned({ title, phase, children }: { title: string; phase: string; children: ReactNode }) {
  return (
    <div className="border border-line p-6 text-sm max-w-3xl">
      <div className="text-[11px] uppercase tracking-wider text-muted font-semibold mb-1">
        Planned: {phase}
      </div>
      <h2 className="font-semibold text-navy mb-2">{title}</h2>
      <div className="text-muted space-y-2">{children}</div>
      <p className="text-muted mt-3 text-xs">
        This module is not implemented yet. No placeholder or simulated results are shown.
      </p>
    </div>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <div className="notice-error" role="alert">
      {error instanceof Error ? error.message : String(error)}
    </div>
  );
}

export function Badge({
  children,
  kind = "neutral",
}: {
  children: ReactNode;
  kind?: "pos" | "warn" | "neg" | "neutral";
}) {
  const cls = { pos: "badge badge-pos", warn: "badge badge-warn", neg: "badge badge-neg", neutral: "badge" }[
    kind
  ];
  return <span className={cls}>{children}</span>;
}
