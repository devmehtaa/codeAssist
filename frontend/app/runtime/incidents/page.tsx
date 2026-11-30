"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { RuntimeShell } from "@/components/runtime/RuntimeShell";
import { fetchJson, postJson } from "@/components/runtime/api";
import type { RemediationAction, RuntimeIncident } from "@/components/runtime/types";

export default function RuntimeIncidentsPage() {
  return (
    <Suspense fallback={<RuntimeShell title="Runtime Incidents"><div className="rounded border border-line bg-white px-4 py-3 text-sm">Loading...</div></RuntimeShell>}>
      <RuntimeIncidentsContent />
    </Suspense>
  );
}

function RuntimeIncidentsContent() {
  const projectId = useSearchParams().get("projectId") ?? "";
  const [incidents, setIncidents] = useState<RuntimeIncident[]>([]);
  const [error, setError] = useState("");
  const [actionStatus, setActionStatus] = useState("");

  useEffect(() => {
    if (!projectId) return;
    fetchJson<RuntimeIncident[]>(`/api/runtime/projects/${encodeURIComponent(projectId)}/incidents`)
      .then(setIncidents)
      .catch((reason) => setError(reason instanceof Error ? reason.message : "Could not load incidents."));
  }, [projectId]);

  return (
    <RuntimeShell projectId={projectId} title="Runtime Incidents">
      {!projectId && <div className="rounded border border-line bg-white px-4 py-3 text-sm">Select a project first.</div>}
      {projectId && (
        <div className="rounded-lg border border-line bg-white shadow-soft">
          <div className="border-b border-line px-4 py-3">
            <h2 className="text-base font-semibold">Incidents</h2>
          </div>
          {error && <div className="px-4 py-3 text-sm text-red-600">{error}</div>}
          {!error && incidents.length === 0 && (
            <div className="px-4 py-8 text-sm text-slate-500">
              No incidents detected yet. Detection rules and RCA workflows will appear here.
            </div>
          )}
          <div className="divide-y divide-line">
            {incidents.map((incident) => (
              <div key={incident.id} className="grid gap-2 px-4 py-3 md:grid-cols-[120px_1fr_180px] md:items-center">
                <div className="text-sm font-semibold uppercase text-slate-600">{incident.severity}</div>
                <div>
                  <div className="font-semibold">{incident.title}</div>
                  {incident.summary && <div className="mt-1 text-sm text-slate-500">{incident.summary}</div>}
                  {incident.recommended_runtime_action && (
                    <div className="mt-2 rounded border border-line bg-panel px-3 py-2 text-sm text-slate-700">
                      {incident.recommended_runtime_action}
                      {incident.root_cause_confidence != null && (
                        <span className="ml-2 text-xs text-slate-500">
                          {(incident.root_cause_confidence * 100).toFixed(0)}% confidence
                        </span>
                      )}
                    </div>
                  )}
                </div>
                <div className="flex flex-col gap-2">
                  <div className="text-sm text-slate-600">{incident.status}</div>
                  {canApproveRestart(incident) && (
                    <button
                      className="rounded bg-accent px-3 py-2 text-sm font-semibold text-white"
                      onClick={() => approveRestart(projectId, incident, setActionStatus)}
                      type="button"
                    >
                      Approve restart
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
          {actionStatus && <div className="border-t border-line px-4 py-3 text-sm text-slate-600">{actionStatus}</div>}
        </div>
      )}
    </RuntimeShell>
  );
}

function canApproveRestart(incident: RuntimeIncident) {
  const recommendation = incident.recommended_runtime_action?.toLowerCase() ?? "";
  return Boolean(
    incident.service_id &&
      incident.latest_agent_id &&
      incident.latest_container_id &&
      (recommendation.includes("restart_container") || (recommendation.includes("restart") && recommendation.includes("container"))),
  );
}

async function approveRestart(projectId: string, incident: RuntimeIncident, setActionStatus: (message: string) => void) {
  if (!incident.service_id || !incident.latest_agent_id || !incident.latest_container_id) return;
  try {
    const action = await postJson<RemediationAction>("/api/remediation/actions", {
      project_id: projectId,
      agent_id: incident.latest_agent_id,
      service_id: incident.service_id,
      container_id: incident.latest_container_id,
      action_type: "restart_container",
      requested_by: "dashboard",
    });
    setActionStatus(`Restart queued as ${action.status}.`);
  } catch (reason) {
    setActionStatus(reason instanceof Error ? reason.message : "Could not approve restart.");
  }
}
