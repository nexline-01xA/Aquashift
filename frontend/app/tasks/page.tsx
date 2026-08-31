"use client";

import Link from "next/link";
import { SectionHeader, LoadingState, ErrorState, EmptyState } from "@/components/States";
import { useTasks } from "@/lib/hooks";

export default function TasksPage() {
  const { data: tasks, loading, error, refresh } = useTasks();

  return (
    <div>
      <SectionHeader title="Tasks" subtitle="Investigation tasks created by the Coordinator Agent" />
      {loading && !tasks && <LoadingState label="Loading tasks" />}
      {error && <ErrorState message={error} onRetry={refresh} />}
      {tasks && tasks.length === 0 && <EmptyState label="No tasks created yet." />}
      {tasks && tasks.length > 0 && (
        <div className="space-y-2">
          {tasks.map((task) => (
            <div key={task.id} className="rounded-sm border border-base-700 bg-base-900 p-4">
              <div className="flex items-center justify-between">
                <p className="text-sm text-base-100">{task.title}</p>
                <span className="rounded-sm border border-base-500 px-2 py-0.5 text-xxs font-mono uppercase text-base-300">
                  {task.status}
                </span>
              </div>
              <p className="mt-1 text-xs text-base-400">{task.description}</p>
              <div className="mt-2 flex items-center gap-4 text-xxs font-mono text-base-400">
                <span>owner {task.owner_ref ?? "unassigned"}</span>
                <span>due {task.deadline ? new Date(task.deadline).toLocaleString() : "—"}</span>
                <Link href={`/incidents/${task.incident_id}`} className="text-signal-teal hover:underline">
                  incident {task.incident_id.slice(0, 8)} →
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
