import hashlib
import math
import os

from langchain_openai import OpenAIEmbeddings

from app.models.schemas import AiProvider


EMBEDDING_DIMENSIONS = 1536


class EmbeddingService:
    def __init__(self, provider: AiProvider = "openai") -> None:
        self.provider = provider
        self._openai_key = os.getenv("OPENAI_API_KEY")
        self._openai_embeddings = (
            OpenAIEmbeddings(model=os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"))
            if provider == "openai" and self._openai_key
            else None
        )

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if self._openai_embeddings:
            return self._openai_embeddings.embed_documents(texts)
        return [_hash_embedding(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        if self._openai_embeddings:
            return self._openai_embeddings.embed_query(text)
        return _hash_embedding(text)


def _hash_embedding(text: str) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    tokens = text.lower().replace("_", " ").replace("-", " ").split()
    for token in tokens:
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:4], "big") % EMBEDDING_DIMENSIONS
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[index] += sign

    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return vector
    return [value / norm for value in vector]
