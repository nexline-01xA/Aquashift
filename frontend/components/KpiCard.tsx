export function KpiCard({
  label,
  value,
  tone = "neutral",
  hint,
}: {
  label: string;
  value: string | number;
  tone?: "neutral" | "warn" | "alert" | "good";
  hint?: string;
}) {
  const toneClass = {
    neutral: "text-base-100",
    warn: "text-signal-amber",
    alert: "text-signal-red",
    good: "text-signal-green",
  }[tone];

  return (
    <div className="rounded-sm border border-base-700 bg-base-900 px-4 py-3">
      <p className="text-xxs uppercase tracking-wide text-base-400">{label}</p>
      <p className={`mt-1 font-mono text-2xl font-semibold ${toneClass}`}>{value}</p>
      {hint && <p className="mt-0.5 text-xxs text-base-400">{hint}</p>}
    </div>
  );
}
