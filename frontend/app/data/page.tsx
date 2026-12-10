"use client";

import { useState, useRef } from "react";
import { post } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Badge, ErrorBox, PageHeader, Section } from "@/components/ui";

type Source = {
  name: string;
  url: string | null;
  license: string;
  vintage: string;
  status: string;
  integration: string;
};

type LbnlStatus = {
  available: boolean;
  path: string | null;
  source: string;
  license: string;
  vintage: string;
};

export default function DataPage() {
  const { data: sources, reload } = useApi<Source[]>("/data/sources");
  const { data: lbnlStatus } = useApi<LbnlStatus>("/data/lbnl/status");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [loading, setLoading] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  async function run(path: string, label: string) {
    setLoading(label);
    setErr(null);
    setMsg(null);
    try {
      const r = await post<Record<string, unknown>>(path);
      setMsg(JSON.stringify(r, null, 2));
      reload();
    } catch (e) {
      setErr(e);
    } finally {
      setLoading(null);
    }
  }

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;

    setLoading("upload");
    setErr(null);
    setMsg(null);
    try {
      const formData = new FormData();
      formData.append("file", file);

      const response = await fetch("/api/data/upload", {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        const error = await response.json().catch(() => ({ detail: response.statusText }));
        throw new Error(error.detail || response.statusText);
      }

      const result = await response.json();
      setMsg(JSON.stringify(result, null, 2));
      reload();
    } catch (e) {
      setErr(e);
    } finally {
      setLoading(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  }

  return (
    <div className="animate-fadeIn">
      <PageHeader
        title="Data Management"
        subtitle="Import project data to get started. Choose from real interconnection queue data or upload your own."
      />
      <ErrorBox error={err} />

      {/* Primary Actions - Import Data */}
      <Section title="Import Project Data">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Upload Your Own */}
          <div className="border border-line rounded p-4 bg-white">
            <h3 className="font-semibold text-navy mb-2">Upload Your Data</h3>
            <p className="text-[12px] text-muted mb-3">
              Import projects from CSV or Excel. Required: name, power_mw.
              Optional: code, energy_mwh, developer, state, county, market, stage.
            </p>
            <div className="flex items-center gap-2">
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv,.xlsx,.xls"
                onChange={handleFileUpload}
                className="text-[12px] file:mr-2 file:py-1 file:px-3 file:rounded file:border-0 file:bg-navy file:text-white file:cursor-pointer"
                disabled={loading !== null}
              />
              {loading === "upload" && <span className="text-[12px] text-muted">Uploading...</span>}
            </div>
          </div>

          {/* LBNL Data */}
          <div className="border border-line rounded p-4 bg-white">
            <h3 className="font-semibold text-navy mb-2">LBNL Queue Data (2025)</h3>
            <p className="text-[12px] text-muted mb-2">
              Real interconnection queue data from Lawrence Berkeley National Laboratory.
            </p>
            {lbnlStatus === undefined ? (
              <p className="text-[12px] text-muted">Checking availability...</p>
            ) : lbnlStatus?.available ? (
              <div className="flex flex-wrap gap-2">
                <button
                  className="btn btn-primary text-[12px]"
                  onClick={() => run("/data/lbnl/load?battery_only=true&limit=50", "lbnl50")}
                  disabled={loading !== null}
                >
                  {loading === "lbnl50" ? "Loading..." : "Load 50 Battery Projects"}
                </button>
                <button
                  className="btn text-[12px]"
                  onClick={() => run("/data/lbnl/load?battery_only=true&limit=200", "lbnl200")}
                  disabled={loading !== null}
                >
                  {loading === "lbnl200" ? "Loading..." : "Load 200"}
                </button>
              </div>
            ) : (
              <p className="text-amber-600 text-[12px]">
                Data file not found. Place LBNL_Ix_Queue_Data_File_thru2025.xlsx in repo root.
              </p>
            )}
            <p className="text-[10px] text-muted mt-2">
              CC BY 4.0 - LBNL and GridTracker
            </p>
          </div>
        </div>
      </Section>

      {/* Test Data */}
      <Section title="Sample Data for Testing">
        <p className="text-[12px] text-muted mb-3">
          Load illustrative sample projects to explore platform features. These are not real projects.
        </p>
        <div className="flex gap-2">
          <button
            className="btn"
            onClick={() => run("/demo/load", "demoLoad")}
            disabled={loading !== null}
          >
            {loading === "demoLoad" ? "Loading..." : "Load Sample Projects"}
          </button>
          <button
            className="btn btn-danger"
            onClick={() => run("/demo/clear", "demoClear")}
            disabled={loading !== null}
          >
            {loading === "demoClear" ? "Clearing..." : "Clear Sample Data"}
          </button>
        </div>
      </Section>

      {/* Data Management */}
      <Section title="Manage Imported Data">
        <div className="flex gap-2 mb-3">
          <button
            className="btn btn-danger text-[12px]"
            onClick={() => run("/data/lbnl/clear", "lbnlClear")}
            disabled={loading !== null}
          >
            {loading === "lbnlClear" ? "Clearing..." : "Clear LBNL Data"}
          </button>
        </div>
      </Section>

      {/* Excel Export */}
      <Section title="Export Data (Excel / Power Query)">
        <p className="text-[12px] text-muted mb-3">
          Download data as CSV for Excel, or connect directly using Power Query for automatic updates.
        </p>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3 mb-4">
          <a
            href="http://localhost:8000/api/export/projects.csv"
            className="btn text-[12px] text-center"
            download
          >
            Export Projects
          </a>
          <a
            href="http://localhost:8000/api/export/assumptions.csv"
            className="btn text-[12px] text-center"
            download
          >
            Export Assumptions
          </a>
          <a
            href="http://localhost:8000/api/export/model-runs.csv"
            className="btn text-[12px] text-center"
            download
          >
            Export Model Runs
          </a>
          <a
            href="http://localhost:8000/api/export/portfolio-summary.csv"
            className="btn text-[12px] text-center"
            download
          >
            Export Portfolio Summary
          </a>
        </div>
        <div className="bg-slate-50 rounded p-3 border border-line">
          <h4 className="font-semibold text-sm mb-2">Connect Excel via Power Query</h4>
          <ol className="text-[12px] text-muted space-y-1 list-decimal list-inside">
            <li>In Excel, go to <strong>Data → Get Data → From Web</strong></li>
            <li>Enter URL: <code className="bg-white px-1 rounded">http://localhost:8000/api/export/projects.csv</code></li>
            <li>Click Load to import the data</li>
            <li>Right-click the query → <strong>Properties → Refresh every X minutes</strong> for auto-updates</li>
          </ol>
          <p className="text-[11px] text-muted mt-2">
            Power Query endpoints: /api/export/projects.csv, /api/export/portfolio-summary.csv, /api/export/risk-analysis.csv
          </p>
        </div>
      </Section>

      {/* Result Display */}
      {msg && (
        <div className="animate-scaleIn">
          <Section title="Result">
            <pre className="text-[11px] bg-slate-50 p-3 rounded overflow-auto max-h-60">{msg}</pre>
          </Section>
        </div>
      )}

      {/* Data Sources Reference */}
      <Section title="Data Sources">
        <table className="data text-[12px]">
          <thead>
            <tr>
              <th>Source</th>
              <th>Status</th>
              <th>License</th>
              <th>Notes</th>
            </tr>
          </thead>
          <tbody>
            {sources?.map((s) => (
              <tr key={s.name}>
                <td>
                  {s.url ? (
                    <a className="link" href={s.url} target="_blank" rel="noreferrer">
                      {s.name}
                    </a>
                  ) : (
                    s.name
                  )}
                </td>
                <td>
                  <Badge kind={s.status === "in_use" ? "pos" : s.status === "available" ? "neutral" : "warn"}>
                    {s.status}
                  </Badge>
                </td>
                <td className="whitespace-normal text-[11px]">{s.license}</td>
                <td className="whitespace-normal text-muted text-[11px]">{s.integration}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>
    </div>
  );
}
