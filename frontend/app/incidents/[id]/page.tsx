"use client";

import { IncidentStatusBadge, SeverityBadge } from "@/components/Badges";
import { ApprovalPanel } from "@/components/ApprovalPanel";
import { AgentTimeline } from "@/components/AgentTimeline";
import { SectionHeader, LoadingState, ErrorState, EmptyState } from "@/components/States";
import {
  useIncident,
  useIncidentEvidence,
  useIncidentProcedure,
  useIncidentRisk,
  useTasks,
} from "@/lib/hooks";
import type { IncidentEvidence } from "@/lib/types";

const SOURCE_LABEL: Record<string, string> = {
  telemetry: "Telemetry",
  operator_note: "Operator Note",
  maintenance: "Historical Maintenance",
  lab: "Lab Observation",
  historical_incident: "Prior Incident",
  sop: "SOP",
};

function groupBySource(items: IncidentEvidence[]) {
  const groups: Record<string, IncidentEvidence[]> = {};
  for (const item of items) {
    groups[item.source_type] = groups[item.source_type] ?? [];
    groups[item.source_type].push(item);
  }
  return groups;
}

export default function IncidentDetailPage({ params }: { params: { id: string } }) {
  const incidentId = params.id;
  const { data: incident, loading: incidentLoading, error: incidentError } = useIncident(incidentId);
  const { data: evidence } = useIncidentEvidence(incidentId);
  const { data: tasks } = useTasks(incidentId);
  const { data: procedure } = useIncidentProcedure(incidentId);
  const { data: risk } = useIncidentRisk(incidentId);

  if (incidentLoading && !incident) return <LoadingState label="Loading incident" />;
  if (incidentError) return <ErrorState message={incidentError} />;
  if (!incident) return <EmptyState label="Incident not found." />;

  const grouped = groupBySource(evidence ?? []);

  return (
    <div className="space-y-6">
      <div>
        <div className="flex items-center justify-between">
          <div>
            <p className="font-mono text-xs text-base-400">{incident.id}</p>
            <h1 className="mt-1 text-lg font-medium text-base-100">{incident.title}</h1>
          </div>
          <IncidentStatusBadge status={incident.status} />
        </div>
        <div className="mt-3 flex flex-wrap gap-4 text-xs text-base-300">
          <SeverityBadge severity={incident.severity} />
          <span>confidence {incident.confidence !== null ? incident.confidence.toFixed(2) : "—"}</span>
          <span>{incident.evidence_ids.length} evidence item(s)</span>
          <span>opened {new Date(incident.created_at).toLocaleString()}</span>
        </div>
      </div>

      <div>
        <SectionHeader title="Pending Approval" subtitle="Actions the Safety Governor is holding for human sign-off" />
        <ApprovalPanel incidentId={incidentId} />
      </div>

      <div>
        <SectionHeader title="Timeline" subtitle="Chronology of contributing observations" />
        {!evidence || evidence.length === 0 ? (
          <EmptyState label="No evidence recorded yet." />
        ) : (
          <ol className="space-y-2 border-l border-base-700 pl-4">
            {[...evidence]
              .sort((a, b) => new Date(a.added_at).getTime() - new Date(b.added_at).getTime())
              .map((item) => (
                <li key={item.id} className="relative">
                  <span className="absolute -left-[19px] top-1 h-2 w-2 rounded-full bg-signal-teal" />
                  <p className="text-xxs font-mono text-base-400">
                    {new Date(item.added_at).toLocaleTimeString()} · {SOURCE_LABEL[item.source_type] ?? item.source_type}
                  </p>
                  <p className="text-sm text-base-100">{item.claim}</p>
                </li>
              ))}
          </ol>
        )}
      </div>

      <div>
        <SectionHeader title="Evidence by Source" />
        {!evidence || evidence.length === 0 ? (
          <EmptyState label="No evidence recorded yet." />
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {Object.entries(grouped).map(([sourceType, items]) => (
              <div key={sourceType} className="rounded-sm border border-base-700 bg-base-900 p-3">
                <p className="text-xxs uppercase tracking-wide text-base-400">
                  {SOURCE_LABEL[sourceType] ?? sourceType}
                </p>
                <ul className="mt-2 space-y-2">
                  {items.map((item) => (
                    <li key={item.id} className="text-xs text-base-100">
                      {item.claim}
                      <span className="ml-2 font-mono text-xxs text-base-400">
                        conf {item.confidence.toFixed(2)}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </div>

      <div>
        <SectionHeader title="Procedure / SOP" subtitle="Structured provenance exactly as retrieved — never a fabricated citation" />
        {procedure ? (
          procedure.found ? (
            <div className="rounded-sm border border-base-700 bg-base-900 p-4">
              <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
                <div>
                  <p className="text-xxs uppercase text-base-400">Document</p>
                  <p className="mt-0.5 text-base-100">{procedure.title}</p>
                </div>
                <div>
                  <p className="text-xxs uppercase text-base-400">Document ID</p>
                  <p className="mt-0.5 font-mono text-xxs text-base-300">{procedure.document_id}</p>
                </div>
                <div>
                  <p className="text-xxs uppercase text-base-400">Revision</p>
                  <p className="mt-0.5 text-base-100">{procedure.revision}</p>
                </div>
                <div>
                  <p className="text-xxs uppercase text-base-400">Section / Page</p>
                  <p className="mt-0.5 text-base-100">
                    §{procedure.section} · p.{procedure.page}
                  </p>
                </div>
              </div>
              <div className="mt-3 border-t border-base-800 pt-3">
                <p className="text-xxs uppercase text-base-400">Relevant excerpt</p>
                <p className="mt-1 text-sm italic text-base-200">&ldquo;{procedure.excerpt}&rdquo;</p>
              </div>
            </div>
          ) : (
            <div className="rounded-sm border border-signal-amber/40 bg-signal-amber/5 p-4 text-sm text-signal-amber">
              {procedure.message}
            </div>
          )
        ) : (
          <EmptyState label="Procedure Agent has not run yet for this incident." />
        )}
      </div>

      <div>
        <SectionHeader title="Risk Assessment" />
        {risk ? (
          <div className="rounded-sm border border-base-700 bg-base-900 p-4">
            <div className="flex flex-wrap items-center gap-4">
              <SeverityBadge severity={risk.severity} />
              <span className="font-mono text-xs text-base-300">score {risk.score}/100</span>
              <span className="font-mono text-xs text-base-300">confidence {risk.confidence.toFixed(2)}</span>
            </div>
            <p className="mt-3 text-sm text-base-100">{risk.uncertainty_statement}</p>
            <p className="mt-3 text-xxs uppercase tracking-wide text-base-400">Contributing factors</p>
            <ul className="mt-1 list-inside list-disc space-y-1 text-xs text-base-300">
              {risk.contributing_factors.map((factor, idx) => (
                <li key={idx}>{factor}</li>
              ))}
            </ul>
          </div>
        ) : (
          <EmptyState label="Risk Agent has not run yet for this incident." />
        )}
      </div>

      <div>
        <SectionHeader title="Tasks" />
        {!tasks || tasks.length === 0 ? (
          <EmptyState label="No investigation task created yet." />
        ) : (
          <div className="space-y-2">
            {tasks.map((task) => (
              <div key={task.id} className="rounded-sm border border-base-700 bg-base-900 p-3">
                <div className="flex items-center justify-between">
                  <p className="text-sm text-base-100">{task.title}</p>
                  <span className="rounded-sm border border-base-500 px-2 py-0.5 text-xxs font-mono uppercase text-base-300">
                    {task.status}
                  </span>
                </div>
                <p className="mt-1 text-xs text-base-400">{task.description}</p>
                <p className="mt-2 text-xxs font-mono text-base-400">
                  owner {task.owner_ref ?? "unassigned"} · due{" "}
                  {task.deadline ? new Date(task.deadline).toLocaleString() : "—"}
                </p>
              </div>
            ))}
          </div>
        )}
      </div>

      <div>
        <SectionHeader title="Agent Executions for This Incident" />
        <AgentTimeline incidentId={incidentId} />
      </div>
    </div>
  );
}
