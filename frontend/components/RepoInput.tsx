"use client";

import { Github, Loader2, Play } from "lucide-react";
import { FormEvent, useState } from "react";

type RepoInputProps = {
  onIndexed: (repoId: string) => void;
};

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export function RepoInput({ onIndexed }: RepoInputProps) {
  const [repoUrl, setRepoUrl] = useState("");
  const [repoId, setRepoId] = useState("");
  const [status, setStatus] = useState("");
  const [isIndexing, setIsIndexing] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!repoUrl.trim()) return;

    setIsIndexing(true);
    setStatus("Indexing repository...");
    try {
      const response = await fetch(`${API_BASE_URL}/repos/index`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repo_url: repoUrl.trim() }),
      });

      if (!response.ok) {
        const error = await response.json().catch(() => null);
        throw new Error(error?.detail ?? "Failed to index repository");
      }

      const data = await response.json();
      setRepoId(data.repo_id);
      onIndexed(data.repo_id);
      setStatus(`Indexed ${data.files_indexed} files and ${data.chunks_indexed} chunks.`);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Indexing failed.");
    } finally {
      setIsIndexing(false);
    }
  }

  return (
    <section className="border-b border-line bg-white px-5 py-4">
      <form className="flex flex-col gap-3 md:flex-row md:items-center" onSubmit={handleSubmit}>
        <label className="flex min-w-0 flex-1 items-center gap-3 rounded-md border border-line bg-panel px-3 py-2 focus-within:border-accent">
          <Github className="shrink-0 text-slate-500" size={19} aria-hidden />
          <input
            value={repoUrl}
            onChange={(event) => setRepoUrl(event.target.value)}
            className="min-w-0 flex-1 bg-transparent text-sm outline-none"
            placeholder="https://github.com/user/project"
            type="url"
          />
        </label>
        <button
          type="submit"
          disabled={isIndexing || !repoUrl.trim()}
          className="inline-flex h-10 items-center justify-center gap-2 rounded-md bg-ink px-4 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {isIndexing ? <Loader2 className="animate-spin" size={17} aria-hidden /> : <Play size={17} aria-hidden />}
          Index Repository
        </button>
      </form>
      <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-slate-600">
        {status && <span>{status}</span>}
        {repoId && (
          <span className="rounded bg-panel px-2 py-1 font-mono text-slate-700">repo_id: {repoId}</span>
        )}
      </div>
    </section>
  );
}
