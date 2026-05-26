from app.db.vector_store import VectorStore
from app.models.schemas import AiProvider, SourceChunk


class CodeRetriever:
    def __init__(
        self,
        vector_store: VectorStore | None = None,
        provider: AiProvider = "openai",
    ) -> None:
        self.vector_store = vector_store or VectorStore(provider=provider)

    def retrieve(self, repo_id: str, question: str, top_k: int = 6) -> list[SourceChunk]:
        hits = self.vector_store.search(repo_id=repo_id, question=question, top_k=top_k)
        sources: list[SourceChunk] = []
        for hit in hits:
            metadata = hit["metadata"]
            sources.append(
                SourceChunk(
                    file_path=str(metadata["file_path"]),
                    language=str(metadata["language"]),
                    start_line=int(metadata["start_line"]),
                    end_line=int(metadata["end_line"]),
                    content=hit["content"],
                    score=hit["score"],
                )
            )
        return sources
