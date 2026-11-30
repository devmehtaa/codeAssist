"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { RuntimeShell } from "@/components/runtime/RuntimeShell";
import { fetchJson } from "@/components/runtime/api";
import type { RuntimeService } from "@/components/runtime/types";

export default function RuntimeServicesPage() {
  return (
    <Suspense fallback={<RuntimeShell title="Runtime Services"><div className="rounded border border-line bg-white px-4 py-3 text-sm">Loading...</div></RuntimeShell>}>
      <RuntimeServicesContent />
    </Suspense>
  );
}

function RuntimeServicesContent() {
  const projectId = useSearchParams().get("projectId") ?? "";
  const [services, setServices] = useState<RuntimeService[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!projectId) return;
    fetchJson<RuntimeService[]>(`/api/runtime/projects/${encodeURIComponent(projectId)}/services`)
      .then(setServices)
      .catch((reason) => setError(reason instanceof Error ? reason.message : "Could not load services."));
  }, [projectId]);

  return (
    <RuntimeShell projectId={projectId} title="Runtime Services">
      {!projectId && <div className="rounded border border-line bg-white px-4 py-3 text-sm">Select a project first.</div>}
      {projectId && (
        <div className="rounded-lg border border-line bg-white shadow-soft">
          <div className="border-b border-line px-4 py-3">
            <h2 className="text-base font-semibold">Detected Containers</h2>
          </div>
          {error && <div className="px-4 py-3 text-sm text-red-600">{error}</div>}
          {!error && services.length === 0 && <div className="px-4 py-8 text-sm text-slate-500">No services detected yet.</div>}
          <div className="divide-y divide-line">
            {services.map((service) => (
              <Link
                key={service.id}
                className="grid gap-3 px-4 py-3 transition hover:bg-panel md:grid-cols-[1fr_120px_120px_100px] md:items-center"
                href={`/runtime/service?projectId=${encodeURIComponent(projectId)}&serviceId=${encodeURIComponent(service.id)}`}
              >
                <div>
                  <div className="font-semibold">{service.name}</div>
                  <div className="mt-1 break-all text-xs text-slate-500">{service.image ?? "unknown image"}</div>
                </div>
                <div className="text-sm text-slate-700">{service.latest_status ?? "unknown"}</div>
                <div className="text-sm text-slate-700">CPU {formatPercent(service.latest_cpu_percent)}</div>
                <div className="text-sm text-slate-700">Restarts {service.latest_restart_count ?? 0}</div>
              </Link>
            ))}
          </div>
        </div>
      )}
    </RuntimeShell>
  );
}

function formatPercent(value?: number | null) {
  return value == null ? "n/a" : `${value.toFixed(1)}%`;
}
