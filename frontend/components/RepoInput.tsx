"use client";

import { Cloud, Github, HardDrive, Loader2, Play } from "lucide-react";
import { FormEvent, useState } from "react";
import type { ReactNode } from "react";
import type { AiProvider } from "@/app/page";

type RepoInputProps = {
  aiProvider: AiProvider;
  onAiProviderChange: (provider: AiProvider) => void;
  onIndexed: (repoId: string) => void;
};

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const POLL_INTERVAL_MS = 2000;

type IndexJob = {
  job_id: string;
  repo_id: string;
  status: "queued" | "running" | "indexed" | "failed";
  progress: number;
  files_indexed: number;
  chunks_indexed: number;
  failed_files: number;
  error?: string | null;
};

export function RepoInput({ aiProvider, onAiProviderChange, onIndexed }: RepoInputProps) {
  const [repoUrl, setRepoUrl] = useState("");
  const [repoId, setRepoId] = useState("");
  const [status, setStatus] = useState("");
  const [isIndexing, setIsIndexing] = useState(false);

  function handleProviderChange(provider: AiProvider) {
    if (provider === aiProvider) return;
    setRepoId("");
    setStatus("");
    onAiProviderChange(provider);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!repoUrl.trim()) return;

    setIsIndexing(true);
    setStatus("Indexing repository...");
    try {
      const response = await fetch(`${API_BASE_URL}/repos/index`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repo_url: repoUrl.trim(), ai_provider: aiProvider }),
      });

      if (!response.ok) {
        const error = await response.json().catch(() => null);
        throw new Error(error?.detail ?? "Failed to index repository");
      }

      const data = await response.json();
      setRepoId(data.repo_id);
      setStatus(`Queued indexing job ${data.job_id}.`);
      await pollIndexJob(data.job_id);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Indexing failed.");
    } finally {
      setIsIndexing(false);
    }
  }

  async function pollIndexJob(jobId: string) {
    while (true) {
      await wait(POLL_INTERVAL_MS);
      const response = await fetch(`${API_BASE_URL}/repos/jobs/${jobId}`);
      if (!response.ok) {
        throw new Error("Could not read indexing job status.");
      }

      const job = (await response.json()) as IndexJob;
      setRepoId(job.repo_id);

      if (job.status === "failed") {
        throw new Error(job.error ?? "Indexing failed.");
      }

      if (job.status === "indexed") {
        onIndexed(job.repo_id);
        setStatus(
          `Indexed ${job.files_indexed} files and ${job.chunks_indexed} chunks with ${labelForProvider(aiProvider)}.`,
        );
        return;
      }

      setStatus(`Indexing repository... ${job.progress}% (${job.files_indexed} files, ${job.chunks_indexed} chunks)`);
    }
  }

  return (
    <section className="border-b border-line bg-white px-5 py-4">
      <form className="flex flex-col gap-3" onSubmit={handleSubmit}>
        <div className="flex flex-col gap-3 md:flex-row md:items-center">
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
        </div>
        <div className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between">
          <div className="inline-grid grid-cols-2 rounded-md border border-line bg-panel p-1 text-sm md:w-fit">
            <ProviderButton
              active={aiProvider === "openai"}
              disabled={isIndexing}
              icon={<Cloud size={16} aria-hidden />}
              label="OpenAI API"
              onClick={() => handleProviderChange("openai")}
            />
            <ProviderButton
              active={aiProvider === "llama"}
              disabled={isIndexing}
              icon={<HardDrive size={16} aria-hidden />}
              label="Local Llama"
              onClick={() => handleProviderChange("llama")}
            />
          </div>
          <span className="text-xs text-slate-600">
            {aiProvider === "llama"
              ? "Uses local hash search and Ollama at localhost:11434."
              : "Uses OpenAI embeddings and chat when OPENAI_API_KEY is configured."}
          </span>
        </div>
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

function ProviderButton({
  active,
  disabled,
  icon,
  label,
  onClick,
}: {
  active: boolean;
  disabled: boolean;
  icon: ReactNode;
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className={`inline-flex h-9 items-center justify-center gap-2 rounded px-3 font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${
        active ? "bg-white text-ink shadow-soft" : "text-slate-600 hover:text-ink"
      }`}
      aria-pressed={active}
    >
      {icon}
      {label}
    </button>
  );
}

function labelForProvider(provider: AiProvider) {
  return provider === "llama" ? "Local Llama" : "OpenAI";
}

function wait(milliseconds: number) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}
