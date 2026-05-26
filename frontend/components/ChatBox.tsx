"use client";

import { Loader2, SendHorizontal } from "lucide-react";
import { FormEvent, useState } from "react";
import type { AiProvider } from "@/app/page";
import { ChatMessage, Message } from "./Message";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export function ChatBox({ aiProvider, repoId }: { aiProvider: AiProvider; repoId: string }) {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: "assistant",
      content: "Index a repository, then ask where a feature lives or how a flow works.",
    },
  ]);
  const [question, setQuestion] = useState("");
  const [isAsking, setIsAsking] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!question.trim() || !repoId || isAsking) return;

    const userMessage: ChatMessage = { role: "user", content: question.trim() };
    setMessages((current) => [...current, userMessage]);
    setQuestion("");
    setIsAsking(true);

    try {
      const response = await fetch(`${API_BASE_URL}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repo_id: repoId, question: userMessage.content, ai_provider: aiProvider }),
      });

      if (!response.ok) {
        const error = await response.json().catch(() => null);
        throw new Error(error?.detail ?? "Chat request failed");
      }

      const data = await response.json();
      setMessages((current) => [
        ...current,
        { role: "assistant", content: data.answer, sources: data.sources },
      ]);
    } catch (error) {
      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          content: error instanceof Error ? error.message : "Something went wrong.",
        },
      ]);
    } finally {
      setIsAsking(false);
    }
  }

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5">
        <div className="mx-auto flex max-w-5xl flex-col gap-4">
          {messages.map((message, index) => (
            <Message key={index} message={message} />
          ))}
          {isAsking && (
            <div className="flex items-center gap-2 text-sm text-slate-500">
              <Loader2 className="animate-spin" size={16} aria-hidden />
              Searching indexed code with {aiProvider === "llama" ? "Local Llama" : "OpenAI"}...
            </div>
          )}
        </div>
      </div>

      <form className="border-t border-line bg-white px-5 py-4" onSubmit={handleSubmit}>
        <div className="mx-auto flex max-w-5xl items-end gap-3">
          <textarea
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            className="max-h-36 min-h-12 flex-1 resize-y rounded-md border border-line bg-panel px-3 py-3 text-sm outline-none focus:border-accent"
            placeholder={repoId ? "Ask about authentication, payments, routing..." : "Index a repository first"}
            disabled={!repoId}
          />
          <button
            type="submit"
            disabled={!repoId || !question.trim() || isAsking}
            className="flex h-12 w-12 shrink-0 items-center justify-center rounded-md bg-accent text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
            aria-label="Send question"
          >
            <SendHorizontal size={20} aria-hidden />
          </button>
        </div>
      </form>
    </section>
  );
}
