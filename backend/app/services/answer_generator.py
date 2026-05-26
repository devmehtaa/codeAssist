import os

from langchain_openai import ChatOpenAI

from app.models.schemas import SourceChunk


SYSTEM_PROMPT = """You are a code understanding assistant.
Answer using only the supplied repository context.
Explain the relevant flow clearly and cite file paths with line ranges.
If the context is insufficient, say what is missing and suggest where to inspect next."""


class AnswerGenerator:
    def __init__(self) -> None:
        self._openai_key = os.getenv("OPENAI_API_KEY")
        self._model = (
            ChatOpenAI(model=os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini"), temperature=0)
            if self._openai_key
            else None
        )

    def answer(self, question: str, sources: list[SourceChunk]) -> str:
        if not sources:
            return "I could not find relevant indexed code for that question."

        context = "\n\n".join(_format_source(source) for source in sources)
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
