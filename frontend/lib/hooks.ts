"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";
import type {
  AgentsResponse,
  ApprovalRequest,
  AuditEvent,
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

export interface PollState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  refresh: () => void;
}

/** Polls `fetcher` on an interval. Deliberately simple (no SSE/WebSocket) —
 * the backend has no push channel yet, and clean short-interval polling
 * satisfies "update automatically without requiring browser refresh" without
 * adding a second live-update mechanism to a phase-4 backend that hasn't
 * been asked to support one. */
export function usePolling<T>(fetcher: () => Promise<T>, intervalMs: number): PollState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  const load = useCallback(async () => {
    try {
      const result = await fetcherRef.current();
      setData(result);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unexpected error contacting backend.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const run = async () => {
      if (!cancelled) await load();
    };
    run();
    const id = setInterval(run, intervalMs);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [intervalMs, load]);

  return { data, loading, error, refresh: load };
}

const FAST = 1200;
const SLOW = 4000;

export const useHealth = () => usePolling<HealthResponse>(() => api.health(), SLOW);
export const useFacility = () => usePolling<FacilityResponse>(() => api.facility(), SLOW);
export const useEvents = () => usePolling<OperationalEvent[]>(() => api.events(), FAST);
export const useIncidents = () => usePolling<Incident[]>(() => api.incidents(), FAST);
export const useIncident = (id: string | null) =>
  usePolling<Incident>(() => (id ? api.incident(id) : Promise.reject(new ApiError(0, "no id"))), FAST);
export const useIncidentEvidence = (id: string | null) =>
  usePolling<IncidentEvidence[]>(
    () => (id ? api.incidentEvidence(id) : Promise.resolve([])),
    FAST
  );
export const useIncidentProcedure = (id: string | null) =>
  usePolling<ProcedureReference | null>(
    () => (id ? api.incidentProcedure(id).catch(() => null) : Promise.resolve(null)),
    FAST
  );
export const useIncidentRisk = (id: string | null) =>
  usePolling<RiskAssessment | null>(
    () => (id ? api.incidentRisk(id).catch(() => null) : Promise.resolve(null)),
    FAST
  );
export const useTasks = (incidentId?: string) =>
  usePolling<Task[]>(() => api.tasks(incidentId), FAST);
export const useHandovers = (incidentId?: string) =>
  usePolling<Handover[]>(() => api.handovers(incidentId), FAST);
export const useAgents = (incidentId?: string) =>
  usePolling<AgentsResponse>(() => api.agents(incidentId), FAST);
export const useAudit = (incidentId?: string) =>
  usePolling<AuditEvent[]>(() => api.audit(incidentId), FAST);
export const usePendingApprovals = (incidentId?: string) =>
  usePolling<ApprovalRequest[]>(() => api.approvals({ incidentId, state: "PENDING" }), FAST);
