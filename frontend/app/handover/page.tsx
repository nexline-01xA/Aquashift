"use client";

import Link from "next/link";
import { SectionHeader, LoadingState, ErrorState, EmptyState } from "@/components/States";
import { useHandovers, useIncident } from "@/lib/hooks";

function HandoverArtifact({ incidentId }: { incidentId: string }) {
  const { data: handovers, loading, error, refresh } = useHandovers(incidentId);
  const { data: incident } = useIncident(incidentId);
  const handover = handovers && handovers.length > 0 ? handovers[0] : null;

  if (loading && !handovers) return <LoadingState label="Loading handover" />;
  if (error) return <ErrorState message={error} onRetry={refresh} />;
  if (!handover) return <EmptyState label="No handover generated for this incident yet." />;

  return (
    <div className="rounded-sm border border-signal-teal/40 bg-base-900">
      <div className="flex items-center justify-between border-b border-base-700 px-5 py-3">
        <div>
          <p className="text-xxs uppercase tracking-wide text-base-400">Shift Handover Artifact</p>
          <Link href={`/incidents/${incidentId}`} className="text-sm text-signal-teal hover:underline">
            Incident {incidentId.slice(0, 8)}
          </Link>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-sm border border-signal-green/40 bg-signal-green/10 px-2 py-1 text-xxs font-mono uppercase tracking-wide text-signal-green">
          <span className="h-1.5 w-1.5 rounded-full bg-current" />
          Ready for Incoming Shift
        </span>
      </div>

      <div className="grid grid-cols-1 gap-5 p-5 lg:grid-cols-2">
        <div className="lg:col-span-2">
          <p className="text-xxs uppercase tracking-wide text-base-400">What changed</p>
          <p className="mt-1 text-sm text-base-100">{handover.what_changed}</p>
        </div>

        <div>
          <p className="text-xxs uppercase tracking-wide text-base-400">Evidence considered</p>
          <ul className="mt-1 list-inside list-disc space-y-1 text-xs text-base-300">
            {handover.evidence_considered.map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
        </div>

        <div>
          <p className="text-xxs uppercase tracking-wide text-base-400">What was ruled out</p>
          <ul className="mt-1 list-inside list-disc space-y-1 text-xs text-base-300">
            {handover.what_was_ruled_out.map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
        </div>

        <div>
          <p className="text-xxs uppercase tracking-wide text-signal-amber">Unresolved</p>
          <ul className="mt-1 list-inside list-disc space-y-1 text-xs text-base-100">
            {handover.unresolved.map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
        </div>

        <div>
          <p className="text-xxs uppercase tracking-wide text-base-400">Relevant SOP</p>
          <ul className="mt-1 list-inside list-disc space-y-1 text-xs text-base-300">
            {handover.sop_references.map((ref, idx) => (
              <li key={idx}>{ref}</li>
            ))}
          </ul>
        </div>

        <div>
          <p className="text-xxs uppercase tracking-wide text-base-400">Current risk</p>
          <p className="mt-1 text-xs text-base-300">
            {incident?.severity ?? "—"} · confidence {incident?.confidence?.toFixed(2) ?? "—"}
          </p>
        </div>

        <div className="lg:col-span-2">
          <p className="text-xxs uppercase tracking-wide text-signal-teal">Next shift must verify</p>
          <ul className="mt-1 list-inside list-disc space-y-1 text-xs text-base-100">
            {handover.must_verify.map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
        </div>

        <div className="lg:col-span-2">
          <p className="text-xxs uppercase tracking-wide text-base-400">Confidence statement</p>
          <p className="mt-1 text-xs text-base-300">{handover.confidence_statement}</p>
        </div>
      </div>

      <div className="border-t border-base-700 px-5 py-2 text-xxs text-base-400">
        Generated {new Date(handover.generated_at).toLocaleString()}
      </div>
    </div>
  );
}

export default function HandoverPage() {
  const { data: handovers, loading, error, refresh } = useHandovers();

  return (
    <div>
      <SectionHeader
        title="Shift Handover"
        subtitle="The operational continuation artifact prepared for the incoming operator"
      />
      {loading && !handovers && <LoadingState label="Loading handovers" />}
      {error && <ErrorState message={error} onRetry={refresh} />}
      {handovers && handovers.length === 0 && (
        <EmptyState label="No handover has been generated yet. Run the canonical incident to produce one." />
      )}
      {handovers && handovers.length > 0 && <HandoverArtifact incidentId={handovers[0].incident_id} />}
    </div>
  );
}
