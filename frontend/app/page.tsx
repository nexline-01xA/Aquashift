"use client";

import Link from "next/link";
import { KpiCard } from "@/components/KpiCard";
import { DemoControlBar } from "@/components/DemoControlBar";
import { EventStream } from "@/components/EventStream";
import { AgentTimeline } from "@/components/AgentTimeline";
import { SectionHeader, LoadingState, ErrorState, EmptyState } from "@/components/States";
import { IncidentStatusBadge, SeverityBadge } from "@/components/Badges";
import { useAgents, useHandovers, useIncidents, usePendingApprovals, useTasks } from "@/lib/hooks";

export default function OverviewPage() {
  const { data: incidents, loading: incidentsLoading, error: incidentsError, refresh: refreshIncidents } =
    useIncidents();
  const { data: tasks } = useTasks();
  const { data: agents } = useAgents();
  const { data: pendingApprovals } = usePendingApprovals();
  const { data: handovers } = useHandovers();

  const activeIncidents = incidents?.filter((i) => i.status !== "RESOLVED") ?? [];
  const primaryIncident = activeIncidents[0] ?? null;

  const openTasks = tasks?.filter((t) => t.status === "open").length ?? 0;
  const workingAgents = agents
    ? Object.values(agents.fleet_status).filter((s) => s === "working" || s === "recovering").length
    : 0;
  const failedAgents = agents ? Object.values(agents.fleet_status).filter((s) => s === "failed").length : 0;
  const latestHandover = handovers && handovers.length > 0 ? handovers[0] : null;

  return (
    <div className="space-y-6">
      <DemoControlBar onChanged={refreshIncidents} />

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <KpiCard
          label="Facility Status"
          value={activeIncidents.length > 0 ? "Incident Active" : "Nominal"}
          tone={activeIncidents.length > 0 ? "warn" : "good"}
        />
        <KpiCard label="Active Incidents" value={activeIncidents.length} tone={activeIncidents.length > 0 ? "warn" : "neutral"} />
        <KpiCard label="Open Tasks" value={openTasks} />
        <KpiCard
          label="Fleet Health"
          value={failedAgents > 0 ? `${failedAgents} failed` : workingAgents > 0 ? `${workingAgents} active` : "Idle"}
          tone={failedAgents > 0 ? "alert" : workingAgents > 0 ? "warn" : "neutral"}
        />
        <KpiCard
          label="Pending Approvals"
          value={pendingApprovals?.length ?? 0}
          tone={(pendingApprovals?.length ?? 0) > 0 ? "warn" : "neutral"}
        />
        <KpiCard
          label="Next Handover"
          value={latestHandover ? "Ready" : "None yet"}
          tone={latestHandover ? "good" : "neutral"}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <div>
          <SectionHeader title="Live Event Stream" subtitle="Telemetry, notes, maintenance, and lab observations" />
          <EventStream />
        </div>

        <div>
          <SectionHeader title="Active Incident" />
          {incidentsLoading && !incidents && <LoadingState label="Loading incidents" />}
          {incidentsError && <ErrorState message={incidentsError} onRetry={refreshIncidents} />}
          {incidents && activeIncidents.length === 0 && (
            <EmptyState label="No active incident. Run the canonical incident to see AQUA//SHIFT correlate weak signals." />
          )}
          {primaryIncident && (
            <Link
              href={`/incidents/${primaryIncident.id}`}
              className="block rounded-sm border border-base-700 bg-base-900 p-4 transition-colors hover:border-signal-teal/50"
            >
              <div className="flex items-center justify-between">
                <p className="font-mono text-xs text-base-400">{primaryIncident.id.slice(0, 8)}</p>
                <IncidentStatusBadge status={primaryIncident.status} />
              </div>
              <p className="mt-2 text-sm text-base-100">{primaryIncident.title}</p>
              <div className="mt-3 flex flex-wrap items-center gap-3">
                <SeverityBadge severity={primaryIncident.severity} />
                <span className="text-xxs text-base-400">
                  confidence {primaryIncident.confidence !== null ? primaryIncident.confidence.toFixed(2) : "—"}
                </span>
                <span className="text-xxs text-base-400">{primaryIncident.evidence_ids.length} evidence item(s)</span>
                <span className="text-xxs text-base-400">
                  opened {new Date(primaryIncident.created_at).toLocaleTimeString()}
                </span>
              </div>
              <p className="mt-3 text-xxs uppercase tracking-wide text-signal-teal">View incident detail →</p>
            </Link>
          )}
        </div>
      </div>

      <div>
        <SectionHeader
          title="Agent Activity Timeline"
          subtitle="Sentinel → Historian → Evidence → Procedure → Risk → Coordinator → Safety Governor → Handover"
        />
        <AgentTimeline />
      </div>
    </div>
  );
}
