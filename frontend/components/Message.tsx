import { Bot, FileCode2, User } from "lucide-react";

export type Source = {
  file_path: string;
  language: string;
  start_line: number;
  end_line: number;
  content: string;
  score?: number | null;
};

export type ChatMessage = {
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
};

export function Message({ message }: { message: ChatMessage }) {
  const isUser = message.role === "user";

  return (
    <article className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}>
      {!isUser && (
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-ink text-white">
          <Bot size={18} aria-hidden />
        </div>
      )}

      <div
        className={`max-w-[78%] rounded-lg border px-4 py-3 text-sm leading-6 shadow-soft ${
          isUser
            ? "border-accent bg-accent text-white"
            : "border-line bg-white text-ink"
        }`}
      >
        <div className="whitespace-pre-wrap">{message.content}</div>
        {message.sources && message.sources.length > 0 && (
          <div className="mt-4 border-t border-line pt-3">
            <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
              Sources
            </div>
            <div className="grid gap-2">
              {message.sources.map((source) => (
                <div
                  key={`${source.file_path}-${source.start_line}-${source.end_line}`}
                  className="flex items-start gap-2 rounded-md bg-panel px-3 py-2 text-xs text-slate-700"
                >
                  <FileCode2 className="mt-0.5 shrink-0 text-mint" size={15} aria-hidden />
                  <span className="break-all">
                    {source.file_path}:{source.start_line}-{source.end_line}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {isUser && (
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-white text-accent shadow-soft">
          <User size={18} aria-hidden />
        </div>
      )}
    </article>
  );
}
