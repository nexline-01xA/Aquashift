// Mirrors backend/app/models/schemas.py and enums.py. Kept hand-in-sync
// deliberately (no codegen yet) — if a field is added on the backend and not
// reflected here, TypeScript will simply not know about it; it won't lie
// about a field that doesn't exist.

export type IncidentStatus =
  | "DETECTED"
  | "INVESTIGATING"
  | "CORRELATED"
  | "ACTION_PENDING"
  | "MONITORING"
  | "HANDOVER_REQUIRED"
  | "RESOLVED";

export type SeverityBand = "LOW" | "MEDIUM" | "MEDIUM_HIGH" | "HIGH" | "CRITICAL";

export type ActionTier =
  | "TIER_A_AUTONOMOUS"
  | "TIER_B_APPROVAL_REQUIRED"
  | "TIER_C_FORBIDDEN";

export type ApprovalState = "PENDING" | "APPROVED" | "REJECTED" | "EXPIRED";

export type AgentExecutionStatus =
  | "idle"
  | "working"
  | "waiting"
  | "failed"
  | "recovering"
  | "completed";

export const AGENT_NAMES = [
  "sentinel",
  "historian",
  "evidence",
  "procedure",
  "risk",
  "coordinator",
  "safety_governor",
  "handover",
] as const;
export type AgentName = (typeof AGENT_NAMES)[number];

export interface Facility {
  id: string;
  name: string;
  timezone: string;
  is_synthetic_demo_data: boolean;
}

export interface Asset {
  id: string;
  facility_id: string;
  tag: string;
  asset_type: string;
  criticality: "low" | "medium" | "high" | "critical";
}

export interface FacilityResponse {
  facility: Facility | null;
  assets: Asset[];
}

export interface OperationalEvent {
  event_type: "telemetry" | "operator_note" | "maintenance" | "lab";
  id: string;
  asset_id: string | null;
  observed_at: string;
  summary: string;
  raw: Record<string, unknown>;
}

export interface Incident {
  id: string;
  facility_id: string;
  asset_id: string | null;
  title: string;
  status: IncidentStatus;
  severity: SeverityBand | null;
  confidence: number | null;
  evidence_ids: string[];
  idempotency_key: string;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
}

export interface IncidentEvidence {
  id: string;
  incident_id: string;
  source_type: "telemetry" | "operator_note" | "maintenance" | "lab" | "historical_incident" | "sop";
  source_id: string;
  claim: string;
  is_observation: boolean;
  confidence: number;
  added_at: string;
  added_by_agent: string;
}

export interface Task {
  id: string;
  incident_id: string;
  title: string;
  description: string;
  owner_ref: string | null;
  deadline: string | null;
  status: "open" | "in_progress" | "done" | "cancelled";
  created_at: string;
  idempotency_key: string;
}

export interface ApprovalRequest {
  id: string;
  proposed_action_id: string;
  incident_id: string;
  summary: string;
  tier: ActionTier;
  state: ApprovalState;
  requested_at: string;
  decided_at: string | null;
  decided_by_ref: string | null;
}

export interface Handover {
  id: string;
  incident_id: string;
  outgoing_shift_id: string;
  incoming_shift_id: string | null;
  what_changed: string;
  evidence_considered: string[];
  what_was_ruled_out: string[];
  unresolved: string[];
  task_ids: string[];
  sop_references: string[];
  must_verify: string[];
  confidence_statement: string;
  generated_at: string;
}

export interface AuditEvent {
  id: string;
  event_type: string;
  incident_id: string | null;
  actor: string;
  summary: string;
  tier: ActionTier | null;
  occurred_at: string;
  metadata: Record<string, unknown>;
}

export interface AgentExecution {
  id: string;
  run_id: string;
  incident_id: string | null;
  agent_name: string;
  status: AgentExecutionStatus;
  started_at: string;
  ended_at: string | null;
  retry_count: number;
  latency_ms: number | null;
  error_class: string | null;
  rationale: string | null;
  provider: string | null;
  model: string | null;
}

export interface AgentsResponse {
  executions: AgentExecution[];
  fleet_status: Record<string, AgentExecutionStatus>;
}

export interface HealthResponse {
  status: string;
  execution_provider: string;
  db_path: string;
  facility_seeded: boolean;
  gemini_model?: string;
}

export interface DemoStartResult {
  run_id: string;
  status: "started";
}

export interface DemoRun {
  id: string;
  status: "pending" | "running" | "completed" | "failed";
  current_step: string | null;
  steps_completed: string[];
  incident_id: string | null;
  error: string | null;
  started_at: string;
  completed_at: string | null;
}

export interface ProcedureReference {
  id: string;
  incident_id: string;
  found: boolean;
  document_id: string | null;
  title: string | null;
  revision: string | null;
  section: string | null;
  page: number | null;
  excerpt: string | null;
  message: string;
  recorded_at: string;
}

export interface RiskAssessment {
  id: string;
  incident_id: string;
  severity: SeverityBand;
  score: number;
  confidence: number;
  uncertainty_statement: string;
  contributing_factors: string[];
  recorded_at: string;
}
