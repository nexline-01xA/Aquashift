import type {
  AgentsResponse,
  ApprovalRequest,
  AuditEvent,
  DemoRun,
  DemoStartResult,
  FacilityResponse,
  Handover,
  HealthResponse,
  Incident,
  IncidentEvidence,
  OperationalEvent,
  ProcedureReference,
  RiskAssessment,
  Task,
} from "./types";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
      cache: "no-store",
    });
  } catch (err) {
    throw new ApiError(
      0,
      `Could not reach AQUA//SHIFT backend at ${API_BASE_URL}. Is it running? (${(err as Error).message})`
    );
  }
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = body.detail ?? detail;
    } catch {
      // response wasn't JSON, keep statusText
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  health: () => request<HealthResponse>("/health"),
  facility: () => request<FacilityResponse>("/api/facility"),
  events: () => request<OperationalEvent[]>("/api/events"),
  incidents: () => request<Incident[]>("/api/incidents"),
  incident: (id: string) => request<Incident>(`/api/incidents/${id}`),
  incidentEvidence: (id: string) => request<IncidentEvidence[]>(`/api/incidents/${id}/evidence`),
  incidentProcedure: (id: string) => request<ProcedureReference>(`/api/incidents/${id}/procedure`),
  incidentRisk: (id: string) => request<RiskAssessment>(`/api/incidents/${id}/risk`),
  tasks: (incidentId?: string) =>
    request<Task[]>(`/api/tasks${incidentId ? `?incident_id=${incidentId}` : ""}`),
  handovers: (incidentId?: string) =>
    request<Handover[]>(`/api/handover${incidentId ? `?incident_id=${incidentId}` : ""}`),
  agents: (incidentId?: string) =>
    request<AgentsResponse>(`/api/agents${incidentId ? `?incident_id=${incidentId}` : ""}`),
  audit: (incidentId?: string) =>
    request<AuditEvent[]>(`/api/audit${incidentId ? `?incident_id=${incidentId}` : ""}`),
  approvals: (params?: { incidentId?: string; state?: string }) => {
    const search = new URLSearchParams();
    if (params?.incidentId) search.set("incident_id", params.incidentId);
    if (params?.state) search.set("state", params.state);
    const qs = search.toString();
    return request<ApprovalRequest[]>(`/api/approvals${qs ? `?${qs}` : ""}`);
  },

  startDemo: (opts?: { useMaliciousNote?: boolean; paceSeconds?: number }) =>
    request<DemoStartResult>("/api/demo/start", {
      method: "POST",
      body: JSON.stringify({
        use_malicious_note: opts?.useMaliciousNote ?? false,
        pace_seconds: opts?.paceSeconds ?? 0.8,
      }),
    }),
  demoStatus: (runId: string) => request<DemoRun>(`/api/demo/status/${runId}`),
  resetDemo: () => request<{ status: string }>("/api/demo/reset", { method: "POST" }),
  injectFailure: (agent: "historian" | "evidence") =>
    request<{ armed_failures: string[] }>("/api/demo/inject-failure", {
      method: "POST",
      body: JSON.stringify({ agent }),
    }),

  approveAction: (approvalId: string) =>
    request<{ approval: ApprovalRequest; tool_execution: unknown }>(
      `/api/approvals/${approvalId}/approve`,
      { method: "POST" }
    ),
  rejectAction: (approvalId: string) =>
    request<{ approval: ApprovalRequest }>(`/api/approvals/${approvalId}/reject`, {
      method: "POST",
    }),
};

export { API_BASE_URL };
