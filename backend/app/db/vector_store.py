from pathlib import Path
from uuid import uuid4

import chromadb

from app.models.schemas import AiProvider
from app.services.chunker import CodeChunk
from app.services.embedder import EmbeddingService


CHROMA_PATH = Path("storage/chroma")
COLLECTION_NAME = "code_chunks"


class VectorStore:
    def __init__(
        self,
        embedding_service: EmbeddingService | None = None,
        provider: AiProvider = "openai",
    ) -> None:
        CHROMA_PATH.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=str(CHROMA_PATH))
        self.collection = self.client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
        self.embedding_service = embedding_service or EmbeddingService(provider=provider)

    def replace_repo_chunks(self, repo_id: str, chunks: list[CodeChunk]) -> None:
        self.delete_repo(repo_id)
        if not chunks:
            return

        documents = [chunk.content for chunk in chunks]
        embeddings = self.embedding_service.embed_documents(documents)
        ids = [f"{repo_id}-{uuid4()}" for _ in chunks]
        self.collection.add(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=[chunk.metadata for chunk in chunks],
        )

    def delete_repo(self, repo_id: str) -> None:
        self.collection.delete(where={"repo_id": repo_id})

    def search(self, repo_id: str, question: str, top_k: int = 6) -> list[dict]:
        query_embedding = self.embedding_service.embed_query(question)
        result = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where={"repo_id": repo_id},
            include=["documents", "metadatas", "distances"],
        )

        documents = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]

        hits: list[dict] = []
        for document, metadata, distance in zip(documents, metadatas, distances):
            hits.append(
                {
                    "content": document,
                    "metadata": metadata,
                    "score": 1 - distance if distance is not None else None,
                }
            )
        return hits
