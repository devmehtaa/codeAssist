"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { RuntimeShell } from "@/components/runtime/RuntimeShell";
import { fetchJson, putJson } from "@/components/runtime/api";
import type { AutoCorrectionPolicy, RuntimeService } from "@/components/runtime/types";

const DEFAULT_POLICY: AutoCorrectionPolicy = {
  project_id: "",
  restart_unhealthy_container_enabled: false,
  min_confidence: 0.8,
  max_runs_per_hour: 1,
  allowed_services: [],
  require_human_approval: true,
};

export default function AutoCorrectionSettingsPage() {
  return (
    <Suspense fallback={<RuntimeShell title="Auto-Correction Settings"><div className="rounded border border-line bg-white px-4 py-3 text-sm">Loading...</div></RuntimeShell>}>
      <AutoCorrectionSettingsContent />
    </Suspense>
  );
}

function AutoCorrectionSettingsContent() {
  const projectId = useSearchParams().get("projectId") ?? "";
  const [policy, setPolicy] = useState<AutoCorrectionPolicy>(DEFAULT_POLICY);
  const [services, setServices] = useState<RuntimeService[]>([]);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    if (!projectId) return;
    fetchJson<AutoCorrectionPolicy>(`/api/runtime/projects/${encodeURIComponent(projectId)}/auto-correction-policy`)
      .then(setPolicy)
      .catch((reason) => setError(reason instanceof Error ? reason.message : "Could not load policy."));
    fetchJson<RuntimeService[]>(`/api/runtime/projects/${encodeURIComponent(projectId)}/services`)
      .then(setServices)
      .catch(() => setServices([]));
  }, [projectId]);

  const selectedServices = useMemo(() => new Set(policy.allowed_services), [policy.allowed_services]);

  return (
    <RuntimeShell projectId={projectId} title="Auto-Correction Settings">
      {!projectId && <div className="rounded border border-line bg-white px-4 py-3 text-sm">Select a project first.</div>}
      {projectId && (
        <div className="grid gap-4">
          <div className="rounded-lg border border-line bg-white p-4 shadow-soft">
            <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
              <div>
                <h2 className="text-base font-semibold">restart_unhealthy_container</h2>
                <p className="mt-1 text-sm text-slate-500">Only low-risk container restarts can be queued automatically.</p>
              </div>
              <label className="flex items-center gap-2 text-sm font-semibold">
                <input
                  checked={policy.restart_unhealthy_container_enabled}
                  className="h-4 w-4"
                  onChange={(event) => setPolicy({ ...policy, restart_unhealthy_container_enabled: event.target.checked })}
                  type="checkbox"
                />
                Enabled
              </label>
            </div>

            <div className="mt-5 grid gap-4 md:grid-cols-3">
              <label className="text-sm font-semibold text-slate-700">
                Min confidence
                <input
                  className="mt-2 w-full rounded border border-line px-3 py-2"
                  max="1"
                  min="0"
                  onChange={(event) => setPolicy({ ...policy, min_confidence: Number(event.target.value) })}
                  step="0.05"
                  type="number"
                  value={policy.min_confidence}
                />
              </label>
              <label className="text-sm font-semibold text-slate-700">
                Max runs/hour
                <input
                  className="mt-2 w-full rounded border border-line px-3 py-2"
                  max="3"
                  min="0"
                  onChange={(event) => setPolicy({ ...policy, max_runs_per_hour: Number(event.target.value) })}
                  step="1"
                  type="number"
                  value={policy.max_runs_per_hour}
                />
              </label>
              <label className="flex items-end gap-2 text-sm font-semibold text-slate-700">
                <input
                  checked={policy.require_human_approval}
                  className="mb-3 h-4 w-4"
                  onChange={(event) => setPolicy({ ...policy, require_human_approval: event.target.checked })}
                  type="checkbox"
                />
                <span className="pb-2">Require human approval</span>
              </label>
            </div>
          </div>

          <div className="rounded-lg border border-line bg-white shadow-soft">
            <div className="border-b border-line px-4 py-3">
              <h2 className="text-base font-semibold">Allowed Services</h2>
            </div>
            {services.length === 0 && <div className="px-4 py-8 text-sm text-slate-500">No services detected yet.</div>}
            <div className="divide-y divide-line">
              {services.map((service) => (
                <label key={service.id} className="flex items-center justify-between gap-3 px-4 py-3 text-sm">
                  <span>
                    <span className="font-semibold">{service.name}</span>
                    <span className="ml-2 text-xs text-slate-500">{service.latest_status ?? "unknown"}</span>
                  </span>
                  <input
                    checked={selectedServices.has(service.id) || selectedServices.has(service.name)}
                    className="h-4 w-4"
                    onChange={(event) => setPolicy({ ...policy, allowed_services: updateAllowedServices(policy.allowed_services, service.id, event.target.checked) })}
                    type="checkbox"
                  />
                </label>
              ))}
            </div>
          </div>

          <div className="flex flex-col gap-3 rounded-lg border border-line bg-white p-4 shadow-soft md:flex-row md:items-center md:justify-between">
            <div className="text-sm text-slate-600">
              {error || status || "Default is OFF. Blocked decisions are recorded in audit logs and remain manual."}
            </div>
            <button
              className="rounded bg-accent px-4 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:bg-slate-300"
              disabled={isSaving}
              onClick={() => savePolicy(projectId, policy, setPolicy, setStatus, setError, setIsSaving)}
              type="button"
            >
              {isSaving ? "Saving..." : "Save settings"}
            </button>
          </div>
        </div>
      )}
    </RuntimeShell>
  );
}

function updateAllowedServices(values: string[], serviceId: string, checked: boolean) {
  const next = new Set(values);
  if (checked) {
    next.add(serviceId);
  } else {
    next.delete(serviceId);
  }
  return Array.from(next);
}

async function savePolicy(
  projectId: string,
  policy: AutoCorrectionPolicy,
  setPolicy: (policy: AutoCorrectionPolicy) => void,
  setStatus: (message: string) => void,
  setError: (message: string) => void,
  setIsSaving: (value: boolean) => void,
) {
  setIsSaving(true);
  setStatus("");
  setError("");
  try {
    const saved = await putJson<AutoCorrectionPolicy>(
      `/api/runtime/projects/${encodeURIComponent(projectId)}/auto-correction-policy`,
      {
        restart_unhealthy_container_enabled: policy.restart_unhealthy_container_enabled,
        min_confidence: policy.min_confidence,
        max_runs_per_hour: policy.max_runs_per_hour,
        allowed_services: policy.allowed_services,
        require_human_approval: policy.require_human_approval,
      },
    );
    setPolicy(saved);
    setStatus("Auto-correction settings saved.");
  } catch (reason) {
    setError(reason instanceof Error ? reason.message : "Could not save settings.");
  } finally {
    setIsSaving(false);
  }
}
