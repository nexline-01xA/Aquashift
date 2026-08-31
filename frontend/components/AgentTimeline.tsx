"use client";

import { useAgents } from "@/lib/hooks";
import { AGENT_NAMES } from "@/lib/types";
import { AgentStatusBadge } from "./Badges";
import { LoadingState, ErrorState, EmptyState } from "./States";

function fmtTime(iso: string | null) {
  if (!iso) return "—";
  return new Date(iso).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function AgentTimeline({ incidentId }: { incidentId?: string }) {
  const { data, loading, error, refresh } = useAgents(incidentId);

  if (loading && !data) return <LoadingState label="Loading agent timeline" />;
  if (error) return <ErrorState message={error} onRetry={refresh} />;

  const executions = data?.executions ?? [];
  const fleetStatus = data?.fleet_status ?? {};

  if (executions.length === 0) {
    return <EmptyState label="No agent executions yet. Run the canonical incident to see the fleet work." />;
  }

  // Chronological, most recent last transition per agent still visible — the
  // whole point of this view is to show the WORKING -> FAILED -> RECOVERING
  // -> WORKING -> COMPLETED sequence, not collapse it.
  const sorted = [...executions].sort(
    (a, b) => new Date(a.started_at).getTime() - new Date(b.started_at).getTime()
  );

  return (
    <div>
      <div className="mb-3 flex flex-wrap gap-2">
        {AGENT_NAMES.map((name) => (
          <div
            key={name}
            className="flex items-center gap-1.5 rounded-sm border border-base-700 bg-base-800 px-2 py-1"
          >
            <span className="font-mono text-xxs text-base-300">{name}</span>
            {fleetStatus[name] ? (
              <AgentStatusBadge status={fleetStatus[name]} />
            ) : (
              <span className="text-xxs font-mono text-base-500">idle</span>
            )}
          </div>
        ))}
      </div>
      <div className="max-h-72 overflow-y-auto">
        <table className="w-full text-left text-xs">
          <thead className="sticky top-0 bg-base-900">
            <tr className="border-b border-base-700 text-xxs uppercase tracking-wide text-base-400">
              <th className="py-1.5 pr-3 font-normal">Agent</th>
              <th className="py-1.5 pr-3 font-normal">Status</th>
              <th className="py-1.5 pr-3 font-normal">Started</th>
              <th className="py-1.5 pr-3 font-normal">Latency</th>
              <th className="py-1.5 pr-3 font-normal">Retry</th>
              <th className="py-1.5 pr-3 font-normal">Error</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((exec) => (
              <tr key={exec.id} className="animate-slide-in border-b border-base-800 last:border-0">
                <td className="py-1.5 pr-3 font-mono text-xxs text-base-100">{exec.agent_name}</td>
                <td className="py-1.5 pr-3">
                  <AgentStatusBadge status={exec.status} />
                </td>
                <td className="py-1.5 pr-3 font-mono text-xxs text-base-400">{fmtTime(exec.started_at)}</td>
                <td className="py-1.5 pr-3 font-mono text-xxs text-base-400">
                  {exec.latency_ms !== null ? `${exec.latency_ms}ms` : "—"}
                </td>
                <td className="py-1.5 pr-3 font-mono text-xxs text-base-400">{exec.retry_count}</td>
                <td className="py-1.5 pr-3 font-mono text-xxs text-signal-red">{exec.error_class ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
