"use client";

import Link from "next/link";
import { IncidentStatusBadge, SeverityBadge } from "@/components/Badges";
import { SectionHeader, LoadingState, ErrorState, EmptyState } from "@/components/States";
import { useIncidents } from "@/lib/hooks";

export default function IncidentsPage() {
  const { data: incidents, loading, error, refresh } = useIncidents();

  return (
    <div>
      <SectionHeader title="Incidents" subtitle="Every incident candidate the Sentinel Agent has opened" />
      {loading && !incidents && <LoadingState label="Loading incidents" />}
      {error && <ErrorState message={error} onRetry={refresh} />}
      {incidents && incidents.length === 0 && (
        <EmptyState label="No incidents yet. Trigger the canonical demo from the Overview page." />
      )}
      {incidents && incidents.length > 0 && (
        <div className="overflow-hidden rounded-sm border border-base-700">
          <table className="w-full text-left text-sm">
            <thead className="bg-base-900">
              <tr className="text-xxs uppercase tracking-wide text-base-400">
                <th className="px-4 py-2 font-normal">Incident</th>
                <th className="px-4 py-2 font-normal">Status</th>
                <th className="px-4 py-2 font-normal">Severity</th>
                <th className="px-4 py-2 font-normal">Confidence</th>
                <th className="px-4 py-2 font-normal">Evidence</th>
                <th className="px-4 py-2 font-normal">Opened</th>
              </tr>
            </thead>
            <tbody>
              {incidents.map((incident) => (
                <tr key={incident.id} className="border-t border-base-800 hover:bg-base-900">
                  <td className="px-4 py-3">
                    <Link href={`/incidents/${incident.id}`} className="text-signal-teal hover:underline">
                      {incident.title}
                    </Link>
                    <p className="mt-0.5 font-mono text-xxs text-base-400">{incident.id}</p>
                  </td>
                  <td className="px-4 py-3">
                    <IncidentStatusBadge status={incident.status} />
                  </td>
                  <td className="px-4 py-3">
                    <SeverityBadge severity={incident.severity} />
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-base-300">
                    {incident.confidence !== null ? incident.confidence.toFixed(2) : "—"}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-base-300">{incident.evidence_ids.length}</td>
                  <td className="px-4 py-3 font-mono text-xs text-base-400">
                    {new Date(incident.created_at).toLocaleString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
