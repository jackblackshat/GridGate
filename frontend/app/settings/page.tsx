"use client";

import { useApi } from "@/lib/useApi";
import { PageHeader, Section } from "@/components/ui";

export default function SettingsPage() {
  const { data } = useApi<{ status: string; engine_version: string; database: string }>("/health");
  return (
    <div className="animate-fadeIn">
      <PageHeader title="Settings" subtitle="Runtime information and privacy." />
      <Section title="System">
        <table className="data">
          <tbody>
            <tr>
              <td>API status</td>
              <td>{data?.status ?? "unreachable"}</td>
            </tr>
            <tr>
              <td>Engine version</td>
              <td>{data?.engine_version ?? "-"}</td>
            </tr>
            <tr>
              <td>Database</td>
              <td>{data?.database ?? "-"}</td>
            </tr>
            <tr>
              <td>API documentation</td>
              <td>
                <a className="link" href="http://localhost:8000/docs" target="_blank" rel="noreferrer">
                  OpenAPI docs (localhost:8000/docs)
                </a>
              </td>
            </tr>
          </tbody>
        </table>
      </Section>
      <Section title="Data storage">
        <ul className="list-disc pl-5 space-y-1">
          <li>All data is stored locally (SQLite by default, PostgreSQL with Docker Compose).</li>
          <li>No telemetry. No project data, documents or assumptions are sent to external services.</li>
          <li>
            To delete a project and all its models, use the API (DELETE /api/projects/&#123;id&#125;); to wipe
            everything, delete the database file or Docker volume (see README).
          </li>
        </ul>
      </Section>
    </div>
  );
}
