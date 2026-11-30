"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { RuntimeShell } from "@/components/runtime/RuntimeShell";
import { fetchJson } from "@/components/runtime/api";
import type { RuntimeProject } from "@/components/runtime/types";

export default function RuntimeProjectsPage() {
  const [projects, setProjects] = useState<RuntimeProject[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    fetchJson<RuntimeProject[]>("/api/runtime/projects")
      .then(setProjects)
      .catch((reason) => setError(reason instanceof Error ? reason.message : "Could not load projects."));
  }, []);

  return (
    <RuntimeShell title="Runtime Projects">
      <div className="rounded-lg border border-line bg-white shadow-soft">
        <div className="border-b border-line px-4 py-3">
          <h2 className="text-base font-semibold">Projects</h2>
        </div>
        {error && <div className="px-4 py-3 text-sm text-red-600">{error}</div>}
        {!error && projects.length === 0 && <div className="px-4 py-8 text-sm text-slate-500">No runtime projects found.</div>}
        <div className="divide-y divide-line">
          {projects.map((project) => (
            <Link
              key={project.id}
              className="flex items-center justify-between gap-4 px-4 py-3 transition hover:bg-panel"
              href={`/runtime/project?projectId=${encodeURIComponent(project.id)}`}
            >
              <div>
                <div className="font-semibold">{project.name}</div>
                <div className="mt-1 font-mono text-xs text-slate-500">{project.id}</div>
              </div>
              <span className="text-sm text-accent">Open</span>
            </Link>
          ))}
        </div>
      </div>
    </RuntimeShell>
  );
}
