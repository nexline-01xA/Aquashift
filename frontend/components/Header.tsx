"use client";

import { useHealth, useFacility } from "@/lib/hooks";

export function Header() {
  const { data: health } = useHealth();
  const { data: facility } = useFacility();

  const facilityOk = !!health && health.status === "ok";

  return (
    <header className="flex items-center justify-between border-b border-base-700 bg-base-900 px-6 py-3">
      <div>
        <p className="text-sm font-medium text-base-100">
          {facility?.facility?.name ?? "Loading facility…"}
        </p>
        <p className="text-xxs text-base-400">Current shift · synthetic operator rotation</p>
      </div>
      <div className="flex items-center gap-6">
        <div className="text-right">
          <p className="text-xxs uppercase tracking-wide text-base-400">System state</p>
          <div className="mt-0.5 flex items-center justify-end gap-1.5">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                facilityOk ? "bg-signal-green" : "bg-signal-red animate-pulse-dot"
              }`}
            />
            <span className="font-mono text-xs text-base-100">
              {facilityOk ? "Nominal" : "Unreachable"}
            </span>
          </div>
        </div>
        <div className="text-right">
          <p className="text-xxs uppercase tracking-wide text-base-400">Execution provider</p>
          <p className="mt-0.5 font-mono text-xs text-signal-amber">
            {health?.execution_provider ?? "…"}
          </p>
        </div>
      </div>
    </header>
  );
}
