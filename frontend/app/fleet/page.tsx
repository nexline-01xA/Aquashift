"use client";

import { useState } from "react";
import { AgentStatusBadge } from "@/components/Badges";
import { SectionHeader, LoadingState, ErrorState } from "@/components/States";
import { useAgents } from "@/lib/hooks";
import type { AgentExecutionStatus, AgentName } from "@/lib/types";

const FLEET_ROWS: { row: AgentName[]; label?: string }[] = [
  { row: ["sentinel"] },
  { row: ["historian", "evidence", "procedure"] },
  { row: ["risk"] },
  { row: ["coordinator"] },
  { row: ["safety_governor"] },
  { row: ["handover"] },
];

const AGENT_PURPOSE: Record<AgentName, string> = {
  sentinel: "Correlates weak signals across sources into an incident candidate.",
  historian: "Recovers institutional memory: prior maintenance and incidents for the asset.",
  evidence: "Normalizes signals into provenance-tagged, confidence-scored evidence.",
  procedure: "Retrieves the relevant SOP section, or admits none was found.",
  risk: "Produces a transparent, coarse severity score with named contributing factors.",
  coordinator: "Proposes legitimate digital actions — never decides what's allowed to run.",
  safety_governor: "Classifies every proposed action into Tier A/B/C and blocks Tier C structurally.",
  handover: "Builds the shift-change package from actual pipeline state.",
};

export default function FleetPage() {
  const { data, loading, error, refresh } = useAgents();
  const [selected, setSelected] = useState<AgentName | null>(null);

  const fleetStatus = data?.fleet_status ?? {};
  const executions = data?.executions ?? [];
  const selectedExecutions = selected ? executions.filter((e) => e.agent_name === selected) : [];
  const lastExecution = selectedExecutions[selectedExecutions.length - 1] ?? null;

  return (
    <div>
      <SectionHeader title="Agent Fleet" subtitle="Topology reflects real execution state, polled from the backend" />
      {loading && !data && <LoadingState label="Loading fleet" />}
      {error && <ErrorState message={error} onRetry={refresh} />}

      <div className="flex flex-col items-center gap-3 py-4">
        {FLEET_ROWS.map((group, idx) => (
          <div key={idx} className="flex flex-col items-center gap-3">
            <div className="flex flex-wrap justify-center gap-3">
              {group.row.map((name) => {
                const status: AgentExecutionStatus = fleetStatus[name] ?? "idle";
                const isSelected = selected === name;
                return (
                  <button
                    key={name}
                    onClick={() => setSelected(name)}
                    className={`w-40 rounded-sm border px-3 py-3 text-left transition-colors ${
                      isSelected ? "border-signal-teal bg-base-800" : "border-base-700 bg-base-900 hover:border-base-500"
                    }`}
                  >
                    <p className="font-mono text-xs text-base-100">{name}</p>
                    <div className="mt-2">
                      <AgentStatusBadge status={status} />
                    </div>
                  </button>
                );
              })}
            </div>
            {idx < FLEET_ROWS.length - 1 && <span className="text-base-600">↓</span>}
          </div>
        ))}
      </div>

      {selected && (
        <div className="mt-4 rounded-sm border border-base-700 bg-base-900 p-4">
          <p className="font-mono text-sm text-base-100">{selected}</p>
          <p className="mt-1 text-xs text-base-300">{AGENT_PURPOSE[selected]}</p>
          {lastExecution ? (
            <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
              <div>
                <p className="text-xxs uppercase text-base-400">Status</p>
                <AgentStatusBadge status={lastExecution.status} />
              </div>
              <div>
                <p className="text-xxs uppercase text-base-400">Latency</p>
                <p className="font-mono text-base-100">
                  {lastExecution.latency_ms !== null ? `${lastExecution.latency_ms}ms` : "—"}
                </p>
              </div>
              <div>
                <p className="text-xxs uppercase text-base-400">Retries</p>
                <p className="font-mono text-base-100">{lastExecution.retry_count}</p>
              </div>
              <div>
                <p className="text-xxs uppercase text-base-400">Run</p>
                <p className="font-mono text-xxs text-base-100">{lastExecution.run_id.slice(0, 8)}</p>
              </div>
              <div>
                <p className="text-xxs uppercase text-base-400">Provider</p>
                <p className="font-mono text-xxs text-base-100">{lastExecution.provider ?? "LOCAL_DETERMINISTIC"}</p>
              </div>
              {lastExecution.model && (
                <div>
                  <p className="text-xxs uppercase text-base-400">Model</p>
                  <p className="font-mono text-xxs text-base-100">{lastExecution.model}</p>
                </div>
              )}
            </div>
          ) : (
            <p className="mt-3 text-xs text-base-400">No executions recorded yet for this agent.</p>
          )}
        </div>
      )}
    </div>
  );
}
