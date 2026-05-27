from uuid import uuid4

from psycopg import connect
from psycopg.rows import dict_row

from app.core.settings import DATABASE_URL
from app.models.schemas import AiProvider, IndexJobResponse, IndexJobStatus


class IndexJobStore:
    def __init__(self) -> None:
        self._ensure_schema()

    def create_job(self, repo_id: str, repo_url: str, ai_provider: AiProvider) -> IndexJobResponse:
        job_id = str(uuid4())
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO indexing_jobs (id, repo_id, repo_url, ai_provider, status, progress)
                    VALUES (%s, %s, %s, %s, 'queued', 0)
                    RETURNING *
                    """,
                    (job_id, repo_id, repo_url, ai_provider),
                )
                return _row_to_response(cursor.fetchone())

    def get_job(self, job_id: str) -> IndexJobResponse | None:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT * FROM indexing_jobs WHERE id = %s", (job_id,))
                row = cursor.fetchone()
        return _row_to_response(row) if row else None

    def mark_running(self, job_id: str) -> None:
        self.update_job(job_id, status="running", progress=10, error=None)

    def mark_indexed(self, job_id: str, files_indexed: int, chunks_indexed: int, failed_files: int) -> None:
        self.update_job(
            job_id,
            status="indexed",
            progress=100,
            files_indexed=files_indexed,
            chunks_indexed=chunks_indexed,
            failed_files=failed_files,
            error=None,
        )

    def mark_failed(self, job_id: str, error: str) -> None:
        self.update_job(job_id, status="failed", error=error)

    def update_job(
        self,
        job_id: str,
        *,
        status: IndexJobStatus | None = None,
        progress: int | None = None,
        files_indexed: int | None = None,
        chunks_indexed: int | None = None,
        failed_files: int | None = None,
        error: str | None = None,
    ) -> None:
        updates: list[str] = ["updated_at = now()"]
        values: list[object] = []
        for column, value in (
            ("status", status),
            ("progress", progress),
            ("files_indexed", files_indexed),
            ("chunks_indexed", chunks_indexed),
            ("failed_files", failed_files),
            ("error", error),
        ):
            if value is None and column != "error":
                continue
            updates.append(f"{column} = %s")
            values.append(value)

        values.append(job_id)
        with connect(DATABASE_URL) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    f"UPDATE indexing_jobs SET {', '.join(updates)} WHERE id = %s",
                    values,
                )

    def _ensure_schema(self) -> None:
        with connect(DATABASE_URL) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS indexing_jobs (
                        id text PRIMARY KEY,
                        repo_id text NOT NULL,
                        repo_url text NOT NULL,
                        ai_provider text NOT NULL,
                        status text NOT NULL,
                        progress integer NOT NULL DEFAULT 0,
                        files_indexed integer NOT NULL DEFAULT 0,
                        chunks_indexed integer NOT NULL DEFAULT 0,
                        failed_files integer NOT NULL DEFAULT 0,
                        error text,
                        created_at timestamptz NOT NULL DEFAULT now(),
                        updated_at timestamptz NOT NULL DEFAULT now()
                    )
                    """
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS indexing_jobs_repo_id_idx ON indexing_jobs (repo_id)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS indexing_jobs_status_idx ON indexing_jobs (status)"
                )


def _row_to_response(row: dict) -> IndexJobResponse:
    return IndexJobResponse(
        job_id=row["id"],
        repo_id=row["repo_id"],
        repo_url=row["repo_url"],
        ai_provider=row["ai_provider"],
        status=row["status"],
        progress=row["progress"],
        files_indexed=row["files_indexed"],
        chunks_indexed=row["chunks_indexed"],
        failed_files=row["failed_files"],
        error=row["error"],
    )
