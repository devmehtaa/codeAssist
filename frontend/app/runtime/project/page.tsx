"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { RuntimeShell } from "@/components/runtime/RuntimeShell";
import { StatusBadge, agentConnectionState } from "@/components/runtime/StatusBadge";
import { fetchJson } from "@/components/runtime/api";
import type { RuntimeAgent } from "@/components/runtime/types";

export default function RuntimeProjectDetailPage() {
  return (
    <Suspense fallback={<RuntimeShell title="Runtime Project"><div className="rounded border border-line bg-white px-4 py-3 text-sm">Loading...</div></RuntimeShell>}>
      <RuntimeProjectDetailContent />
    </Suspense>
  );
}

function RuntimeProjectDetailContent() {
  const projectId = useSearchParams().get("projectId") ?? "";
  const [agents, setAgents] = useState<RuntimeAgent[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!projectId) return;
    fetchJson<RuntimeAgent[]>(`/api/runtime/projects/${encodeURIComponent(projectId)}/agents`)
      .then(setAgents)
      .catch((reason) => setError(reason instanceof Error ? reason.message : "Could not load agents."));
  }, [projectId]);

  return (
    <RuntimeShell projectId={projectId} title="Runtime Project">
      {!projectId && <div className="rounded border border-line bg-white px-4 py-3 text-sm">Select a project first.</div>}
      {projectId && (
        <div className="grid gap-4">
          <div className="rounded-lg border border-line bg-white p-4 shadow-soft">
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Project ID</div>
            <div className="mt-1 font-mono text-sm">{projectId}</div>
            <div className="mt-4 flex gap-2">
              <Link className="rounded bg-accent px-3 py-2 text-sm font-semibold text-white" href={`/runtime/services?projectId=${projectId}`}>
                View Services
              </Link>
              <Link className="rounded border border-line px-3 py-2 text-sm font-semibold text-slate-700" href={`/runtime/incidents?projectId=${projectId}`}>
                View Incidents
              </Link>
            </div>
          </div>

          <div className="rounded-lg border border-line bg-white shadow-soft">
            <div className="border-b border-line px-4 py-3">
              <h2 className="text-base font-semibold">Connected Agents</h2>
            </div>
            {error && <div className="px-4 py-3 text-sm text-red-600">{error}</div>}
            {!error && agents.length === 0 && <div className="px-4 py-8 text-sm text-slate-500">No agents have checked in yet.</div>}
            <div className="divide-y divide-line">
              {agents.map((agent) => (
                <div key={agent.id} className="grid gap-3 px-4 py-3 md:grid-cols-[1fr_auto_auto] md:items-center">
                  <div>
                    <div className="font-semibold">{agent.name}</div>
                    <div className="mt-1 text-xs text-slate-500">
                      {agent.host_name ?? "unknown host"} · {agent.version ?? "unknown version"} · {agent.containers_seen} containers
                    </div>
                  </div>
                  <StatusBadge state={agentConnectionState(agent.last_seen_at)} />
                  <div className="text-xs text-slate-500">{agent.last_seen_at ? new Date(agent.last_seen_at).toLocaleString() : "never"}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </RuntimeShell>
  );
}
