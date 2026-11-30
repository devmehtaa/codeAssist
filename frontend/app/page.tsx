"use client";

import { useState } from "react";
import { ChatBox } from "@/components/ChatBox";
import { RepoInput } from "@/components/RepoInput";

export type AiProvider = "openai" | "llama";

export default function Home() {
  const [repoId, setRepoId] = useState("");
  const [aiProvider, setAiProvider] = useState<AiProvider>("openai");

  function handleProviderChange(provider: AiProvider) {
    setAiProvider(provider);
    setRepoId("");
  }

  return (
    <main className="flex h-screen flex-col bg-[#eef1f5]">
      <header className="border-b border-line bg-ink px-5 py-4 text-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold">Codebase Assistant</h1>
            <p className="mt-1 text-sm text-slate-300">Repository-aware answers with file citations</p>
          </div>
          <div className="hidden rounded-md bg-white/10 px-3 py-2 text-xs text-slate-200 md:block">
            FastAPI + PostgreSQL/pgvector + LangChain
          </div>
        </div>
      </header>
      <RepoInput aiProvider={aiProvider} onAiProviderChange={handleProviderChange} onIndexed={setRepoId} />
      <ChatBox aiProvider={aiProvider} repoId={repoId} />
    </main>
  );
}
