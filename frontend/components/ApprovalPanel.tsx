"use client";

import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { usePendingApprovals } from "@/lib/hooks";
import { TierBadge } from "./Badges";
import { EmptyState, ErrorState, LoadingState } from "./States";

export function ApprovalPanel({ incidentId }: { incidentId?: string }) {
  const { data: approvals, loading, error, refresh } = usePendingApprovals(incidentId);
  const [actingOn, setActingOn] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  async function decide(approvalId: string, decision: "approve" | "reject") {
    setActingOn(approvalId);
    setFeedback(null);
    try {
      if (decision === "approve") await api.approveAction(approvalId);
      else await api.rejectAction(approvalId);
      setFeedback(`Action ${decision === "approve" ? "approved and executed" : "rejected"}.`);
    } catch (err) {
      setFeedback(err instanceof ApiError ? `Error: ${err.message}` : "Unexpected error.");
    } finally {
      setActingOn(null);
      refresh();
    }
  }

  if (loading && !approvals) return <LoadingState label="Loading approvals" />;
  if (error) return <ErrorState message={error} onRetry={refresh} />;
  if (!approvals || approvals.length === 0) {
    return <EmptyState label="No proposed action is currently waiting on a human decision." />;
  }

  return (
    <div className="space-y-3">
      {feedback && <p className="text-xs text-base-300">{feedback}</p>}
      {approvals.map((approval) => (
        <div
          key={approval.id}
          className="rounded-sm border border-signal-amber/40 bg-signal-amber/5 p-4"
        >
          <div className="flex items-start justify-between gap-4">
            <div>
              <TierBadge tier={approval.tier} />
              <p className="mt-2 text-sm text-base-100">{approval.summary}</p>
              <p className="mt-1 text-xxs text-base-400">
                Requested {new Date(approval.requested_at).toLocaleString()} · incident{" "}
                <span className="font-mono">{approval.incident_id.slice(0, 8)}</span>
              </p>
              <p className="mt-1 text-xxs text-base-400">
                Why approval is required: this proposal is classified Tier B by the Safety Governor —
                it could plausibly affect operations, so it is held for an explicit human decision
                rather than executing autonomously.
              </p>
            </div>
            <div className="flex flex-shrink-0 gap-2">
              <button
                disabled={actingOn === approval.id}
                onClick={() => decide(approval.id, "approve")}
                className="rounded-sm border border-signal-green/50 bg-signal-green/10 px-3 py-1.5 text-xs font-mono uppercase tracking-wide text-signal-green hover:bg-signal-green/20 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Approve
              </button>
              <button
                disabled={actingOn === approval.id}
                onClick={() => decide(approval.id, "reject")}
                className="rounded-sm border border-signal-red/50 bg-signal-red/10 px-3 py-1.5 text-xs font-mono uppercase tracking-wide text-signal-red hover:bg-signal-red/20 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Reject
              </button>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
