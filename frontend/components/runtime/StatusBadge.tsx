const STATUS_STYLES = {
  connected: "border-emerald-200 bg-emerald-50 text-emerald-700",
  warning: "border-amber-200 bg-amber-50 text-amber-700",
  disconnected: "border-slate-200 bg-slate-100 text-slate-600",
};

export function StatusBadge({ state }: { state: "connected" | "warning" | "disconnected" }) {
  return (
    <span className={`inline-flex rounded border px-2 py-1 text-xs font-semibold ${STATUS_STYLES[state]}`}>
      {state}
    </span>
  );
}

export function agentConnectionState(lastSeenAt?: string | null): "connected" | "warning" | "disconnected" {
  if (!lastSeenAt) return "disconnected";

  const ageMs = Date.now() - new Date(lastSeenAt).getTime();
  if (ageMs < 60_000) return "connected";
  if (ageMs <= 300_000) return "warning";
  return "disconnected";
}
