"use client";

import { useState } from "react";
import type { ProjectRow } from "@/lib/api";
import { post } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Badge, PageHeader, Section } from "@/components/ui";

type DocumentType = "investment-memo" | "ic-presentation";

interface GeneratingState {
  projectId: number;
  type: DocumentType;
}

export default function ReportsPage() {
  const { data } = useApi<ProjectRow[]>("/projects");
  const [generating, setGenerating] = useState<GeneratingState | null>(null);
  const [error, setError] = useState<string | null>(null);

  const generateDocument = async (
    modelVersionId: number,
    projectId: number,
    projectCode: string,
    version: number,
    type: DocumentType,
    draft: boolean = false
  ) => {
    setGenerating({ projectId, type });
    setError(null);

    try {
      const response = await fetch(
        `/api/documents/model-versions/${modelVersionId}/${type}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ draft_watermark: draft }),
        }
      );

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || `Failed to generate ${type}`);
      }

      // Get the blob and download it
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      const typeName = type === "investment-memo" ? "Investment_Memo" : "IC_Presentation";
      const extension = type === "investment-memo" ? "pdf" : "pptx";
      a.download = `GridGate_${projectCode}_v${version}_${typeName}.${extension}`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate document");
    } finally {
      setGenerating(null);
    }
  };

  return (
    <div className="animate-fadeIn">
      <PageHeader title="Reports" subtitle="Exports generated from saved model versions." />

      <Section title="Available exports (latest saved version)">
        <table className="data">
          <thead>
            <tr>
              <th>Project</th>
              <th>Version</th>
              <th>Excel financial model</th>
              <th>Monthly cash flows (CSV)</th>
            </tr>
          </thead>
          <tbody>
            {data?.map((p) => (
              <tr key={p.id}>
                <td>
                  {p.code} {p.name} {p.is_synthetic && <Badge>synthetic</Badge>}
                </td>
                <td>{p.model_version ? `v${p.model_version}` : "-"}</td>
                <td>
                  {p.model_version_id ? (
                    <a className="link" href={`/api/model-versions/${p.model_version_id}/export.xlsx`}>
                      Download .xlsx
                    </a>
                  ) : (
                    "no model"
                  )}
                </td>
                <td>
                  {p.model_version_id ? (
                    <a className="link" href={`/api/model-versions/${p.model_version_id}/monthly.csv`}>
                      Download .csv
                    </a>
                  ) : (
                    "-"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="text-[11px] text-muted mt-2">
          Project comparison CSV is on the Project Portfolio page.
        </p>
      </Section>

      <Section title="Investment Memorandum & IC Presentation">
        <p className="text-sm text-muted mb-4">
          Generate professional documents from saved model data including financial analysis,
          risk assessment, and scenario sensitivity. Investment Memo is PDF, IC Presentation is PPTX.
        </p>

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded mb-4">
            {error}
          </div>
        )}

        <table className="data">
          <thead>
            <tr>
              <th>Project</th>
              <th>Version</th>
              <th>Investment Memo</th>
              <th>IC Presentation</th>
            </tr>
          </thead>
          <tbody>
            {data?.map((p) => (
              <tr key={p.id}>
                <td>
                  {p.code} {p.name} {p.is_synthetic && <Badge>synthetic</Badge>}
                </td>
                <td>{p.model_version ? `v${p.model_version}` : "-"}</td>
                <td>
                  {p.model_version_id && p.model_version ? (
                    <button
                      className="link text-left"
                      onClick={() =>
                        generateDocument(
                          p.model_version_id!,
                          p.id,
                          p.code,
                          p.model_version!,
                          "investment-memo"
                        )
                      }
                      disabled={generating?.projectId === p.id && generating?.type === "investment-memo"}
                    >
                      {generating?.projectId === p.id && generating?.type === "investment-memo"
                        ? "Generating..."
                        : "Generate PDF"}
                    </button>
                  ) : (
                    "no model"
                  )}
                </td>
                <td>
                  {p.model_version_id && p.model_version ? (
                    <button
                      className="link text-left"
                      onClick={() =>
                        generateDocument(
                          p.model_version_id!,
                          p.id,
                          p.code,
                          p.model_version!,
                          "ic-presentation"
                        )
                      }
                      disabled={generating?.projectId === p.id && generating?.type === "ic-presentation"}
                    >
                      {generating?.projectId === p.id && generating?.type === "ic-presentation"
                        ? "Generating..."
                        : "Generate PPTX"}
                    </button>
                  ) : (
                    "-"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="text-[11px] text-muted mt-2">
          Documents include executive summary, project overview, financial analysis, credit metrics,
          risk assessment, and scenario sensitivity.
        </p>
      </Section>
    </div>
  );
}
