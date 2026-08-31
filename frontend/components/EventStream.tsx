"use client";

import { useEvents } from "@/lib/hooks";
import { LoadingState, ErrorState, EmptyState } from "./States";

const EVENT_LABEL: Record<string, string> = {
  telemetry: "Telemetry",
  operator_note: "Operator Note",
  maintenance: "Maintenance",
  lab: "Lab",
};

const EVENT_COLOR: Record<string, string> = {
  telemetry: "text-signal-blue",
  operator_note: "text-signal-amber",
  maintenance: "text-base-300",
  lab: "text-signal-teal",
};

export function EventStream() {
  const { data: events, loading, error, refresh } = useEvents();

  if (loading && !events) return <LoadingState label="Loading event stream" />;
  if (error) return <ErrorState message={error} onRetry={refresh} />;
  if (!events || events.length === 0) return <EmptyState label="No operational events yet. Run the canonical incident to populate the stream." />;

  const sorted = [...events].sort(
    (a, b) => new Date(b.observed_at).getTime() - new Date(a.observed_at).getTime()
  );

  return (
    <div className="max-h-96 overflow-y-auto">
      <table className="w-full text-left text-xs">
        <thead className="sticky top-0 bg-base-900">
          <tr className="border-b border-base-700 text-xxs uppercase tracking-wide text-base-400">
            <th className="py-1.5 pr-3 font-normal">Time</th>
            <th className="py-1.5 pr-3 font-normal">Source</th>
            <th className="py-1.5 pr-3 font-normal">Observation</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((event) => (
            <tr key={event.id} className="animate-slide-in border-b border-base-800 last:border-0">
              <td className="py-1.5 pr-3 font-mono text-xxs text-base-400 whitespace-nowrap">
                {new Date(event.observed_at).toLocaleString(undefined, {
                  month: "short",
                  day: "numeric",
                  hour: "2-digit",
                  minute: "2-digit",
                })}
              </td>
              <td className={`py-1.5 pr-3 font-mono text-xxs whitespace-nowrap ${EVENT_COLOR[event.event_type] ?? "text-base-300"}`}>
                {EVENT_LABEL[event.event_type] ?? event.event_type}
              </td>
              <td className="py-1.5 pr-3 text-base-100">{event.summary}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
