"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useHealth } from "@/lib/hooks";

const NAV_ITEMS = [
  { href: "/", label: "Overview" },
  { href: "/incidents", label: "Incidents" },
  { href: "/tasks", label: "Tasks" },
  { href: "/handover", label: "Shift Handover" },
  { href: "/fleet", label: "Agent Fleet" },
  { href: "/audit", label: "Audit Trail" },
];

export function Nav() {
  const pathname = usePathname();
  const { data: health } = useHealth();
  return (
    <nav className="flex h-full w-52 flex-shrink-0 flex-col border-r border-base-700 bg-base-900">
      <div className="border-b border-base-700 px-4 py-5">
        <p className="font-mono text-lg font-semibold tracking-tight text-base-100">
          AQUA<span className="text-signal-teal">{"//"}</span>SHIFT
        </p>
        <p className="mt-1 text-xxs text-base-400">Continuity layer</p>
      </div>
      <ul className="flex-1 space-y-0.5 px-2 py-3">
        {NAV_ITEMS.map((item) => {
          const active = item.href === "/" ? pathname === "/" : pathname?.startsWith(item.href);
          return (
            <li key={item.href}>
              <Link
                href={item.href}
                className={`block rounded-sm px-3 py-2 text-sm transition-colors ${
                  active
                    ? "bg-base-800 text-signal-teal"
                    : "text-base-300 hover:bg-base-800 hover:text-base-100"
                }`}
              >
                {item.label}
              </Link>
            </li>
          );
        })}
      </ul>
      <div className="border-t border-base-700 px-4 py-3">
        <p className="text-xxs text-base-400">Execution provider</p>
        <p className="mt-0.5 font-mono text-xxs text-signal-amber">
          {health?.execution_provider ?? "…"}
        </p>
        {health?.execution_provider === "GOOGLE_ADK_GEMINI" && health.gemini_model && (
          <p className="mt-0.5 font-mono text-xxs text-base-400">{health.gemini_model}</p>
        )}
      </div>
    </nav>
  );
}
