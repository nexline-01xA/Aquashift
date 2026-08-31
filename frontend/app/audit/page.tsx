"use client";

import { TierBadge } from "@/components/Badges";
import { SectionHeader, LoadingState, ErrorState, EmptyState } from "@/components/States";
import { useAudit } from "@/lib/hooks";

export default function AuditPage() {
  const { data: events, loading, error, refresh } = useAudit();

  const sorted = events ? [...events].sort((a, b) => new Date(b.occurred_at).getTime() - new Date(a.occurred_at).getTime()) : [];

  return (
    <div>
      <SectionHeader title="Audit Trail" subtitle="Every Safety Governor decision and agent action, in order" />
      {loading && !events && <LoadingState label="Loading audit trail" />}
      {error && <ErrorState message={error} onRetry={refresh} />}
      {events && events.length === 0 && <EmptyState label="No audit events yet." />}
      {sorted.length > 0 && (
        <div className="overflow-hidden rounded-sm border border-base-700">
          <table className="w-full text-left text-xs">
            <thead className="bg-base-900">
              <tr className="text-xxs uppercase tracking-wide text-base-400">
                <th className="px-4 py-2 font-normal">Time</th>
                <th className="px-4 py-2 font-normal">Actor</th>
                <th className="px-4 py-2 font-normal">Action</th>
                <th className="px-4 py-2 font-normal">Result</th>
                <th className="px-4 py-2 font-normal">Tier</th>
                <th className="px-4 py-2 font-normal">Incident</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((event) => (
                <tr key={event.id} className="border-t border-base-800">
                  <td className="whitespace-nowrap px-4 py-2 font-mono text-xxs text-base-400">
                    {new Date(event.occurred_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-2 font-mono text-xxs text-base-300">{event.actor}</td>
                  <td className="px-4 py-2 font-mono text-xxs text-signal-teal">{event.event_type}</td>
                  <td className="px-4 py-2 text-base-100">{event.summary}</td>
                  <td className="px-4 py-2">{event.tier && <TierBadge tier={event.tier} />}</td>
                  <td className="px-4 py-2 font-mono text-xxs text-base-400">
                    {event.incident_id ? event.incident_id.slice(0, 8) : "—"}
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
