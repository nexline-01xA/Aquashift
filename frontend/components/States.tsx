export function LoadingState({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-8 text-sm text-base-400">
      <span className="h-1.5 w-1.5 animate-pulse-dot rounded-full bg-signal-teal" />
      <span className="font-mono text-xs uppercase tracking-wide">{label}…</span>
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="rounded-sm border border-signal-red/40 bg-signal-red/5 px-4 py-3 text-sm text-signal-red">
      <p className="font-mono text-xs uppercase tracking-wide">Connection problem</p>
      <p className="mt-1 text-base-100">{message}</p>
      {onRetry && (
        <button
          onClick={onRetry}
          className="mt-2 rounded-sm border border-signal-red/40 px-2 py-1 text-xxs font-mono uppercase tracking-wide text-signal-red hover:bg-signal-red/10"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({ label }: { label: string }) {
  return (
    <div className="rounded-sm border border-dashed border-base-600 px-4 py-8 text-center text-sm text-base-400">
      {label}
    </div>
  );
}

export function SectionHeader({
  title,
  subtitle,
  action,
}: {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="mb-3 flex items-end justify-between border-b border-base-700 pb-2">
      <div>
        <h2 className="font-mono text-xs uppercase tracking-widest text-base-300">{title}</h2>
        {subtitle && <p className="mt-0.5 text-xxs text-base-400">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}
