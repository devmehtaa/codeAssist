"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { RuntimeShell } from "@/components/runtime/RuntimeShell";
import { fetchJson, postJson, putJson } from "@/components/runtime/api";
import type { IndexedRepo, RemediationAction, RuntimeServiceDetail, ServiceRepoMapping } from "@/components/runtime/types";

export default function RuntimeServiceDetailPage() {
  return (
    <Suspense fallback={<RuntimeShell title="Service Detail"><div className="rounded border border-line bg-white px-4 py-3 text-sm">Loading...</div></RuntimeShell>}>
      <RuntimeServiceDetailContent />
    </Suspense>
  );
}

function RuntimeServiceDetailContent() {
  const params = useSearchParams();
  const projectId = params.get("projectId") ?? "";
  const serviceId = params.get("serviceId") ?? "";
  const [detail, setDetail] = useState<RuntimeServiceDetail | null>(null);
  const [error, setError] = useState("");
  const [actionStatus, setActionStatus] = useState("");
  const [isRestarting, setIsRestarting] = useState(false);
  const [repos, setRepos] = useState<IndexedRepo[]>([]);
  const [selectedRepoId, setSelectedRepoId] = useState("");
  const [mappingStatus, setMappingStatus] = useState("");
  const [isSavingMapping, setIsSavingMapping] = useState(false);

  useEffect(() => {
    if (!projectId || !serviceId) return;
    fetchJson<RuntimeServiceDetail>(
      `/api/runtime/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}`,
    )
      .then((serviceDetail) => {
        setDetail(serviceDetail);
        setSelectedRepoId(serviceDetail.repo_mapping?.repo_id ?? "");
      })
      .catch((reason) => setError(reason instanceof Error ? reason.message : "Could not load service."));
  }, [projectId, serviceId]);

  useEffect(() => {
    fetchJson<IndexedRepo[]>("/repos")
      .then(setRepos)
      .catch(() => setRepos([]));
  }, []);

  return (
    <RuntimeShell projectId={projectId} title="Service Detail">
      {(!projectId || !serviceId) && <div className="rounded border border-line bg-white px-4 py-3 text-sm">Select a service first.</div>}
      {error && <div className="rounded border border-line bg-white px-4 py-3 text-sm text-red-600">{error}</div>}
      {detail && (
        <div className="grid gap-4">
          <div className="rounded-lg border border-line bg-white p-4 shadow-soft">
            <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
              <div>
                <h2 className="text-lg font-semibold">{detail.service.name}</h2>
                <div className="mt-1 break-all text-xs text-slate-500">{detail.service.image ?? "unknown image"}</div>
              </div>
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
                <div className="rounded border border-line bg-panel px-3 py-2 text-sm">{detail.service.latest_status ?? "unknown"}</div>
                <button
                  className="rounded bg-accent px-3 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:bg-slate-300"
                  disabled={isRestarting || !detail.service.latest_agent_id || !detail.service.latest_container_id}
                  onClick={() => requestRestart(projectId, detail, setActionStatus, setIsRestarting)}
                  type="button"
                >
                  {isRestarting ? "Queuing..." : "Approve restart"}
                </button>
              </div>
            </div>
            {actionStatus && <div className="mt-3 text-sm text-slate-600">{actionStatus}</div>}
            <div className="mt-4 grid gap-3 md:grid-cols-4">
              <Metric label="CPU" value={formatPercent(detail.service.latest_cpu_percent)} />
              <Metric label="Memory" value={formatBytes(detail.service.latest_memory_usage_bytes, detail.service.latest_memory_limit_bytes)} />
              <Metric label="Restarts" value={String(detail.service.latest_restart_count ?? 0)} />
              <Metric label="Health" value={detail.service.latest_health_status ?? "unknown"} />
            </div>
          </div>

          <div className="rounded-lg border border-line bg-white p-4 shadow-soft">
            <div className="flex flex-col gap-3 md:flex-row md:items-end">
              <div className="flex-1">
                <label className="text-sm font-semibold text-slate-700" htmlFor="repo-mapping">
                  Source repository
                </label>
                <select
                  className="mt-2 w-full rounded border border-line bg-white px-3 py-2 text-sm"
                  id="repo-mapping"
                  onChange={(event) => setSelectedRepoId(event.target.value)}
                  value={selectedRepoId}
                >
                  <option value="">No mapped repo</option>
                  {repos.map((repo) => (
                    <option key={repo.id} value={repo.id}>
                      {repo.url} ({repo.chunk_count} chunks)
                    </option>
                  ))}
                </select>
              </div>
              <button
                className="rounded bg-ink px-3 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:bg-slate-300"
                disabled={isSavingMapping || !selectedRepoId}
                onClick={() => saveRepoMapping(projectId, detail, repos, selectedRepoId, setDetail, setMappingStatus, setIsSavingMapping)}
                type="button"
              >
                {isSavingMapping ? "Saving..." : "Save mapping"}
              </button>
            </div>
            {mappingStatus && <div className="mt-3 text-sm text-slate-600">{mappingStatus}</div>}
          </div>

          <div className="rounded-lg border border-line bg-white shadow-soft">
            <div className="border-b border-line px-4 py-3">
              <h2 className="text-base font-semibold">Recent Logs</h2>
            </div>
            {detail.recent_logs.length === 0 && <div className="px-4 py-8 text-sm text-slate-500">No logs stored for this service yet.</div>}
            <div className="max-h-[520px] overflow-y-auto bg-[#111827] px-4 py-3 font-mono text-xs text-slate-100">
              {detail.recent_logs.map((log) => (
                <div key={log.id} className="border-b border-white/5 py-2">
                  <span className="text-slate-400">{new Date(log.log_timestamp).toLocaleString()}</span>
                  <span className="ml-3 whitespace-pre-wrap">{log.message}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </RuntimeShell>
  );
}

async function saveRepoMapping(
  projectId: string,
  detail: RuntimeServiceDetail,
  repos: IndexedRepo[],
  selectedRepoId: string,
  setDetail: (detail: RuntimeServiceDetail) => void,
  setMappingStatus: (message: string) => void,
  setIsSavingMapping: (value: boolean) => void,
) {
  const repo = repos.find((item) => item.id === selectedRepoId);
  if (!repo) return;

  setIsSavingMapping(true);
  setMappingStatus("");
  try {
    const mapping = await putJson<ServiceRepoMapping>(
      `/api/runtime/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(detail.service.id)}/repo-mapping`,
      {
        repo_id: repo.id,
        repo_url: repo.url,
      },
    );
    setDetail({ ...detail, repo_mapping: mapping });
    setMappingStatus("Mapping saved. Future incident RCA will use this repository for source-level analysis.");
  } catch (reason) {
    setMappingStatus(reason instanceof Error ? reason.message : "Could not save mapping.");
  } finally {
    setIsSavingMapping(false);
  }
}

async function requestRestart(
  projectId: string,
  detail: RuntimeServiceDetail,
  setActionStatus: (message: string) => void,
  setIsRestarting: (value: boolean) => void,
) {
  const agentId = detail.service.latest_agent_id;
  const containerId = detail.service.latest_container_id;
  if (!agentId || !containerId) return;

  setIsRestarting(true);
  setActionStatus("");
  try {
    const action = await postJson<RemediationAction>("/api/remediation/actions", {
      project_id: projectId,
      agent_id: agentId,
      service_id: detail.service.id,
      container_id: containerId,
      action_type: "restart_container",
      requested_by: "dashboard",
    });
    setActionStatus(`Restart queued as ${action.status}. The Docker agent will execute it on its next poll.`);
  } catch (reason) {
    setActionStatus(reason instanceof Error ? reason.message : "Could not queue restart.");
  } finally {
    setIsRestarting(false);
  }
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded border border-line bg-panel px-3 py-3">
      <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1 text-sm font-semibold">{value}</div>
    </div>
  );
}

function formatPercent(value?: number | null) {
  return value == null ? "n/a" : `${value.toFixed(1)}%`;
}

function formatBytes(used?: number | null, limit?: number | null) {
  if (used == null) return "n/a";
  const usedMb = used / 1024 / 1024;
  if (limit == null || limit === 0) return `${usedMb.toFixed(0)} MB`;
  const limitMb = limit / 1024 / 1024;
  return `${usedMb.toFixed(0)} / ${limitMb.toFixed(0)} MB`;
}
