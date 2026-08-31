"use client";

import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { DemoRun } from "@/lib/types";

type Busy = "run" | "reset" | "fail" | null;

const STATUS_POLL_MS = 400;

function stepLabel(step: string | null): string {
  if (!step) return "";
  if (step.startsWith("event:telemetry:")) return `Telemetry: ${step.split(":")[2]}`;
  if (step === "event:operator_note") return "Operator note logged";
  if (step === "event:lab_observation") return "Lab observation received";
  if (step.startsWith("agent:")) return `${step.split(":")[1]} agent running`;
  if (step === "done") return "Complete";
  return step;
}

export function DemoControlBar({ onChanged }: { onChanged?: () => void }) {
  const [busy, setBusy] = useState<Busy>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [armedFailure, setArmedFailure] = useState<string | null>(null);
  const [activeRun, setActiveRun] = useState<DemoRun | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  function pollRun(runId: string) {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(async () => {
      try {
        const run = await api.demoStatus(runId);
        setActiveRun(run);
        onChanged?.();
        if (run.status === "completed" || run.status === "failed") {
          if (pollRef.current) clearInterval(pollRef.current);
          setBusy(null);
          setMessage(
            run.status === "completed"
              ? run.incident_id
                ? `Incident ${run.incident_id.slice(0, 8)} — pipeline ran end to end.`
                : "Signals did not correlate — no incident opened."
              : `Run failed: ${run.error ?? "unknown error"}`
          );
        }
      } catch (err) {
        if (pollRef.current) clearInterval(pollRef.current);
        setBusy(null);
        setMessage(err instanceof ApiError ? `Error: ${err.message}` : "Unexpected error.");
      }
    }, STATUS_POLL_MS);
  }

  async function startRun() {
    setBusy("run");
    setMessage(null);
    setActiveRun(null);
    try {
      const started = await api.startDemo({ paceSeconds: 0.8 });
      pollRun(started.run_id);
    } catch (err) {
      setBusy(null);
      setMessage(err instanceof ApiError ? `Error: ${err.message}` : "Unexpected error.");
    }
  }

  async function armFailure() {
    setBusy("fail");
    setMessage(null);
    try {
      const result = await api.injectFailure("historian");
      setArmedFailure(result.armed_failures[0] ?? null);
      setMessage(
        `Armed one-time failure on: ${result.armed_failures.join(", ") || "none"}. Run the incident to see recovery.`
      );
    } catch (err) {
      setMessage(err instanceof ApiError ? `Error: ${err.message}` : "Unexpected error.");
    } finally {
      setBusy(null);
      onChanged?.();
    }
  }

  async function reset() {
    setBusy("reset");
    setMessage(null);
    if (pollRef.current) clearInterval(pollRef.current);
    try {
      await api.resetDemo();
      setArmedFailure(null);
      setActiveRun(null);
      setMessage("Demo state reset. Facility re-seeded.");
    } catch (err) {
      setMessage(err instanceof ApiError ? `Error: ${err.message}` : "Unexpected error.");
    } finally {
      setBusy(null);
      onChanged?.();
    }
  }

  const isRunning = activeRun?.status === "running" || activeRun?.status === "pending";

  return (
    <div className="rounded-sm border border-base-700 bg-base-900 px-4 py-3">
      <div className="flex flex-wrap items-center gap-3">
        <button
          disabled={busy !== null}
          onClick={startRun}
          className="rounded-sm border border-signal-teal/50 bg-signal-teal/10 px-3 py-1.5 text-xs font-mono uppercase tracking-wide text-signal-teal hover:bg-signal-teal/20 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {busy === "run" ? "Running…" : "Run Canonical Incident"}
        </button>

        <button
          disabled={busy !== null}
          onClick={armFailure}
          className="rounded-sm border border-signal-amber/50 bg-signal-amber/10 px-3 py-1.5 text-xs font-mono uppercase tracking-wide text-signal-amber hover:bg-signal-amber/20 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {busy === "fail" ? "Arming…" : "Inject Worker Failure"}
        </button>

        <button
          disabled={busy !== null}
          onClick={reset}
          className="rounded-sm border border-base-500 px-3 py-1.5 text-xs font-mono uppercase tracking-wide text-base-200 hover:bg-base-800 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {busy === "reset" ? "Resetting…" : "Reset"}
        </button>

        {message && <p className="ml-1 text-xs text-base-300">{message}</p>}
        {armedFailure && !isRunning && (
          <span className="ml-auto rounded-sm border border-signal-amber/40 bg-signal-amber/10 px-2 py-1 text-xxs font-mono uppercase text-signal-amber">
            failure armed: {armedFailure}
          </span>
        )}
      </div>

      {isRunning && activeRun && (
        <div className="mt-3 flex items-center gap-2 border-t border-base-800 pt-3">
          <span className="h-1.5 w-1.5 animate-pulse-dot rounded-full bg-signal-teal" />
          <span className="font-mono text-xs text-signal-teal">{stepLabel(activeRun.current_step)}</span>
          <span className="text-xxs text-base-500">
            ({activeRun.steps_completed.length} step{activeRun.steps_completed.length === 1 ? "" : "s"} so far)
          </span>
        </div>
      )}
    </div>
  );
}
