import os
import json
from urllib.error import URLError
from urllib.request import Request, urlopen

from langchain_openai import ChatOpenAI

from app.models.schemas import AiProvider, SourceChunk


SYSTEM_PROMPT = """You are a code understanding assistant.
Answer using only the supplied repository context.
Explain the relevant flow clearly and cite file paths with line ranges.
If the context is insufficient, say what is missing and suggest where to inspect next."""


class AnswerGenerator:
    def __init__(self, provider: AiProvider = "openai") -> None:
        self.provider = provider
        self._openai_key = os.getenv("OPENAI_API_KEY")
        self._model = (
            ChatOpenAI(model=os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini"), temperature=0)
            if provider == "openai" and self._openai_key
            else None
        )
        self._ollama_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        self._llama_model = os.getenv("LLAMA_CHAT_MODEL", "llama3.1")
        self._ollama_timeout = int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "300"))

    def answer(self, question: str, sources: list[SourceChunk]) -> str:
        if not sources:
            return "I could not find relevant indexed code for that question."

        context = "\n\n".join(_format_source(source) for source in sources)
        if self.provider == "llama":
            return self._answer_with_ollama(question, sources, context)

        if not self._model:
            return _fallback_answer(question, sources)

        response = self._model.invoke(
            [
                ("system", SYSTEM_PROMPT),
                (
                    "human",
                    f"Question:\n{question}\n\nRepository context:\n{context}\n\nAnswer with citations.",
                ),
            ]
        )
        return str(response.content)

    def _answer_with_ollama(
        self,
        question: str,
        sources: list[SourceChunk],
        context: str,
    ) -> str:
        payload = {
            "model": self._llama_model,
            "stream": False,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": (
                        f"Question:\n{question}\n\n"
                        f"Repository context:\n{context}\n\n"
                        "Answer with citations."
                    ),
                },
            ],
        }
        request = Request(
            f"{self._ollama_url.rstrip('/')}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urlopen(request, timeout=self._ollama_timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (OSError, URLError, TimeoutError, json.JSONDecodeError):
            return (
                "Local Llama is selected, but Ollama did not return an answer. "
                "Make sure Ollama is running and the configured model is installed.\n\n"
                f"{_fallback_answer(question, sources)}"
            )

        content = data.get("message", {}).get("content")
        if not content:
            return _fallback_answer(question, sources)
        return str(content)


def _format_source(source: SourceChunk) -> str:
    return (
        f"FILE: {source.file_path}:{source.start_line}-{source.end_line}\n"
        f"LANGUAGE: {source.language}\n"
        f"CONTENT:\n{source.content}"
    )


def _fallback_answer(question: str, sources: list[SourceChunk]) -> str:
    citations = "\n".join(
        f"- {source.file_path}:{source.start_line}-{source.end_line}" for source in sources
    )
    return (
        "OpenAI is not configured, so I returned the most relevant chunks instead of a synthesized "
        f"LLM answer.\n\nQuestion: {question}\n\nRelevant files:\n{citations}"
    )
