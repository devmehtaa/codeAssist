import json
from typing import Any

from app.db.index_jobs import IndexJobStore
from app.db.vector_store import VectorStore
from app.models.schemas import AiProvider
from app.services.chunker import chunk_files
from app.services.embedder import EmbeddingService
from app.services.file_loader import load_repository_files
from app.services.repo_cloner import clone_repository


def process_index_job(job_id: str, repo_url: str, ai_provider: AiProvider) -> None:
    jobs = IndexJobStore()
    jobs.mark_running(job_id)

    try:
        repo_id, repo_path = clone_repository(repo_url)
        jobs.update_job(job_id, progress=35)

        files = load_repository_files(repo_path)
        jobs.update_job(job_id, progress=55, files_indexed=len(files))

        chunks = chunk_files(repo_id, files)
        jobs.update_job(job_id, progress=75, chunks_indexed=len(chunks))

        VectorStore(embedding_service=EmbeddingService(provider=ai_provider)).replace_repo_chunks(
            repo_id,
            repo_url,
            chunks,
        )
        jobs.mark_indexed(
            job_id,
            files_indexed=len(files),
            chunks_indexed=len(chunks),
            failed_files=0,
        )
    except Exception as exc:
        jobs.mark_failed(job_id, str(exc))
        raise


def handler(event: dict[str, Any], _context: object) -> dict[str, object]:
    failures: list[dict[str, str]] = []
    for record in event.get("Records", []):
        try:
            payload = json.loads(record["body"])
            process_index_job(
                job_id=payload["job_id"],
                repo_url=payload["repo_url"],
                ai_provider=payload.get("ai_provider", "openai"),
            )
        except Exception:
            failures.append({"itemIdentifier": record["messageId"]})

    return {"batchItemFailures": failures}
