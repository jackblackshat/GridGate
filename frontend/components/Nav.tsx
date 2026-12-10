"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const ITEMS = [
  { href: "/", label: "Overview" },
  { href: "/projects", label: "Project Portfolio" },
  { href: "/grid", label: "Grid Intelligence" },
  { href: "/risk", label: "Interconnection Risk" },
  { href: "/development", label: "Development Finance" },
  { href: "/underwriting", label: "Project Underwriting" },
  { href: "/allocation", label: "Portfolio Allocation" },
  { href: "/reports", label: "Reports" },
  { href: "/data", label: "Data Management" },
  { href: "/settings", label: "Settings" },
];

export function Nav() {
  const path = usePathname();
  return (
    <nav className="w-56 shrink-0 bg-navy text-cloud min-h-screen" aria-label="Main">
      <div className="px-4 py-4 border-b border-navy-3">
        <div className="flex items-center gap-2">
          <span className="inline-block w-2 h-2 bg-lime" aria-hidden="true" />
          <span className="font-semibold tracking-tight">GridGate</span>
        </div>
        <div className="text-[10px] text-[#9fb0c8] leading-tight mt-1">
          BESS Development Risk &amp; Capital Allocation Platform
        </div>
      </div>
      <ul className="py-2">
        {ITEMS.map((it) => {
          const active = it.href === "/" ? path === "/" : path.startsWith(it.href);
          return (
            <li key={it.href}>
              <Link
                href={it.href}
                aria-current={active ? "page" : undefined}
                className={`flex items-center gap-2 px-4 py-1.5 text-[13px] ${
                  active ? "bg-navy-2 text-cloud font-medium" : "text-[#c3cedd]"
                }`}
              >
                <span
                  className={`inline-block w-1.5 h-1.5 ${active ? "bg-lime" : "bg-transparent"}`}
                  aria-hidden="true"
                />
                <span className="flex-1">{it.label}</span>
              </Link>
            </li>
          );
        })}
      </ul>
      <div className="px-4 py-3 text-[10px] text-[#7f90a9] border-t border-navy-3">
        Local-first. No telemetry. AGPL-3.0.
      </div>
    </nav>
  );
}
