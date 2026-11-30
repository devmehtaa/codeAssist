from psycopg import connect
from psycopg.rows import dict_row

from app.core.settings import DATABASE_URL
from app.models.schemas import AiProvider
from app.services.chunker import CodeChunk
from app.services.embedder import EMBEDDING_DIMENSIONS, EmbeddingService


class VectorStore:
    def __init__(
        self,
        embedding_service: EmbeddingService | None = None,
        provider: AiProvider = "openai",
    ) -> None:
        self.embedding_service = embedding_service or EmbeddingService(provider=provider)
        self._ensure_schema()

    def replace_repo_chunks(self, repo_id: str, repo_url: str, chunks: list[CodeChunk]) -> None:
        self.delete_repo(repo_id)
        if not chunks:
            return

        documents = [chunk.content for chunk in chunks]
        embeddings = self.embedding_service.embed_documents(documents)

        with connect(DATABASE_URL) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO repos (id, url)
                    VALUES (%s, %s)
                    ON CONFLICT (id) DO UPDATE SET
                        url = EXCLUDED.url,
                        updated_at = now()
                    """,
                    (repo_id, repo_url),
                )

                file_ids: dict[str, int] = {}
                for chunk in chunks:
                    if chunk.file_path in file_ids:
                        continue
                    cursor.execute(
                        """
                        INSERT INTO files (repo_id, path, language)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (repo_id, path) DO UPDATE SET
                            language = EXCLUDED.language
                        RETURNING id
                        """,
                        (repo_id, chunk.file_path, chunk.language),
                    )
                    file_ids[chunk.file_path] = int(cursor.fetchone()[0])

                cursor.executemany(
                    """
                    INSERT INTO chunks (
                        repo_id,
                        file_id,
                        file_path,
                        language,
                        start_line,
                        end_line,
                        content,
                        embedding
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s::vector)
                    """,
                    [
                        (
                            chunk.repo_id,
                            file_ids[chunk.file_path],
                            chunk.file_path,
                            chunk.language,
                            chunk.start_line,
                            chunk.end_line,
                            chunk.content,
                            _vector_literal(embedding),
                        )
                        for chunk, embedding in zip(chunks, embeddings)
                    ],
                )

    def delete_repo(self, repo_id: str) -> None:
        with connect(DATABASE_URL) as conn:
            with conn.cursor() as cursor:
                cursor.execute("DELETE FROM repos WHERE id = %s", (repo_id,))

    def list_repos(self) -> list[dict]:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        repos.id,
                        repos.url,
                        repos.created_at,
                        repos.updated_at,
                        count(DISTINCT files.id) AS file_count,
                        count(chunks.id) AS chunk_count
                    FROM repos
                    LEFT JOIN files ON files.repo_id = repos.id
                    LEFT JOIN chunks ON chunks.repo_id = repos.id
                    GROUP BY repos.id, repos.url, repos.created_at, repos.updated_at
                    ORDER BY repos.updated_at DESC
                    """
                )
                return [dict(row) for row in cursor.fetchall()]

    def search(self, repo_id: str, question: str, top_k: int = 6) -> list[dict]:
        query_embedding = self.embedding_service.embed_query(question)
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        content,
                        file_path,
                        language,
                        start_line,
                        end_line,
                        1 - (embedding <=> %s::vector) AS score
                    FROM chunks
                    WHERE repo_id = %s
                    ORDER BY embedding <=> %s::vector
                    LIMIT %s
                    """,
                    (
                        _vector_literal(query_embedding),
                        repo_id,
                        _vector_literal(query_embedding),
                        top_k,
                    ),
                )
                rows = cursor.fetchall()

        return [
            {
                "content": row["content"],
                "metadata": {
                    "file_path": row["file_path"],
                    "language": row["language"],
                    "start_line": row["start_line"],
                    "end_line": row["end_line"],
                },
                "score": row["score"],
            }
            for row in rows
        ]

    def _ensure_schema(self) -> None:
        with connect(DATABASE_URL) as conn:
            with conn.cursor() as cursor:
                cursor.execute("CREATE EXTENSION IF NOT EXISTS vector")
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS repos (
                        id text PRIMARY KEY,
                        url text NOT NULL,
                        created_at timestamptz NOT NULL DEFAULT now(),
                        updated_at timestamptz NOT NULL DEFAULT now()
                    )
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS files (
                        id bigserial PRIMARY KEY,
                        repo_id text NOT NULL REFERENCES repos(id) ON DELETE CASCADE,
                        path text NOT NULL,
                        language text NOT NULL,
                        created_at timestamptz NOT NULL DEFAULT now(),
                        UNIQUE (repo_id, path)
                    )
                    """
                )
                cursor.execute(
                    f"""
                    CREATE TABLE IF NOT EXISTS chunks (
                        id bigserial PRIMARY KEY,
                        repo_id text NOT NULL REFERENCES repos(id) ON DELETE CASCADE,
                        file_id bigint NOT NULL REFERENCES files(id) ON DELETE CASCADE,
                        file_path text NOT NULL,
                        language text NOT NULL,
                        start_line integer NOT NULL,
                        end_line integer NOT NULL,
                        content text NOT NULL,
                        embedding vector({EMBEDDING_DIMENSIONS}) NOT NULL,
                        created_at timestamptz NOT NULL DEFAULT now()
                    )
                    """
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS chunks_repo_id_idx ON chunks (repo_id)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS chunks_file_path_idx ON chunks (file_path)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS chunks_language_idx ON chunks (language)"
                )
                cursor.execute(
                    """
                    CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw_idx
                    ON chunks USING hnsw (embedding vector_cosine_ops)
                    """
                )


def _vector_literal(values: list[float]) -> str:
    return "[" + ",".join(str(value) for value in values) + "]"
