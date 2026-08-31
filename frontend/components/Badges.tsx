import type { ActionTier, AgentExecutionStatus, ApprovalState, IncidentStatus, SeverityBand } from "@/lib/types";

function Pill({
  label,
  colorClass,
  dot,
  pulse,
}: {
  label: string;
  colorClass: string;
  dot?: boolean;
  pulse?: boolean;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-sm border px-2 py-0.5 text-xxs font-mono uppercase tracking-wide ${colorClass}`}
    >
      {dot && (
        <span
          className={`h-1.5 w-1.5 rounded-full bg-current ${pulse ? "animate-pulse-dot" : ""}`}
        />
      )}
      {label}
    </span>
  );
}

const INCIDENT_STATUS_STYLE: Record<IncidentStatus, string> = {
  DETECTED: "border-signal-amber/40 text-signal-amber bg-signal-amber/10",
  INVESTIGATING: "border-signal-blue/40 text-signal-blue bg-signal-blue/10",
  CORRELATED: "border-signal-blue/40 text-signal-blue bg-signal-blue/10",
  ACTION_PENDING: "border-signal-amber/40 text-signal-amber bg-signal-amber/10",
  MONITORING: "border-signal-teal/40 text-signal-teal bg-signal-teal/10",
  HANDOVER_REQUIRED: "border-signal-amber/40 text-signal-amber bg-signal-amber/10",
  RESOLVED: "border-signal-green/40 text-signal-green bg-signal-green/10",
};

export function IncidentStatusBadge({ status }: { status: IncidentStatus }) {
  return <Pill label={status.replace(/_/g, " ")} colorClass={INCIDENT_STATUS_STYLE[status]} dot />;
}

const SEVERITY_STYLE: Record<SeverityBand, string> = {
  LOW: "border-base-500 text-base-200 bg-base-800",
  MEDIUM: "border-signal-blue/40 text-signal-blue bg-signal-blue/10",
  MEDIUM_HIGH: "border-signal-amber/40 text-signal-amber bg-signal-amber/10",
  HIGH: "border-signal-red/40 text-signal-red bg-signal-red/10",
  CRITICAL: "border-signal-red/60 text-signal-red bg-signal-red/20",
};

export function SeverityBadge({ severity }: { severity: SeverityBand | null }) {
  if (!severity) return <Pill label="unassessed" colorClass="border-base-500 text-base-300 bg-base-800" />;
  return <Pill label={severity.replace(/_/g, "-")} colorClass={SEVERITY_STYLE[severity]} />;
}

const AGENT_STATUS_STYLE: Record<AgentExecutionStatus, string> = {
  idle: "border-base-500 text-base-300 bg-base-800",
  working: "border-signal-blue/40 text-signal-blue bg-signal-blue/10",
  waiting: "border-signal-amber/40 text-signal-amber bg-signal-amber/10",
  failed: "border-signal-red/40 text-signal-red bg-signal-red/10",
  recovering: "border-signal-amber/40 text-signal-amber bg-signal-amber/10",
  completed: "border-signal-green/40 text-signal-green bg-signal-green/10",
};

export function AgentStatusBadge({ status }: { status: AgentExecutionStatus }) {
  const pulse = status === "working" || status === "recovering";
  return <Pill label={status} colorClass={AGENT_STATUS_STYLE[status]} dot pulse={pulse} />;
}

const TIER_STYLE: Record<ActionTier, string> = {
  TIER_A_AUTONOMOUS: "border-signal-green/40 text-signal-green bg-signal-green/10",
  TIER_B_APPROVAL_REQUIRED: "border-signal-amber/40 text-signal-amber bg-signal-amber/10",
  TIER_C_FORBIDDEN: "border-signal-red/40 text-signal-red bg-signal-red/10",
};

const TIER_LABEL: Record<ActionTier, string> = {
  TIER_A_AUTONOMOUS: "Tier A · Autonomous",
  TIER_B_APPROVAL_REQUIRED: "Tier B · Approval Required",
  TIER_C_FORBIDDEN: "Tier C · Forbidden",
};

export function TierBadge({ tier }: { tier: ActionTier }) {
  return <Pill label={TIER_LABEL[tier]} colorClass={TIER_STYLE[tier]} />;
}

const APPROVAL_STYLE: Record<ApprovalState, string> = {
  PENDING: "border-signal-amber/40 text-signal-amber bg-signal-amber/10",
  APPROVED: "border-signal-green/40 text-signal-green bg-signal-green/10",
  REJECTED: "border-signal-red/40 text-signal-red bg-signal-red/10",
  EXPIRED: "border-base-500 text-base-300 bg-base-800",
};

export function ApprovalStateBadge({ state }: { state: ApprovalState }) {
  return <Pill label={state} colorClass={APPROVAL_STYLE[state]} />;
}
