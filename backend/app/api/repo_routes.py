import json

import boto3
from fastapi import APIRouter, BackgroundTasks, HTTPException

from app.core.settings import INDEX_QUEUE_URL
from app.db.index_jobs import IndexJobStore
from app.db.vector_store import VectorStore
from app.models.schemas import IndexedRepoResponse, IndexJobResponse, RepoIndexRequest, RepoIndexResponse
from app.services.repo_cloner import repo_id_for_url
from app.workers.index_repo import process_index_job


router = APIRouter(prefix="/repos", tags=["repositories"])


@router.get("", response_model=list[IndexedRepoResponse])
def list_indexed_repositories() -> list[IndexedRepoResponse]:
    return [IndexedRepoResponse(**row) for row in VectorStore().list_repos()]


@router.post("/index", response_model=RepoIndexResponse)
def index_repository(payload: RepoIndexRequest, background_tasks: BackgroundTasks) -> RepoIndexResponse:
    repo_url = str(payload.repo_url)
    try:
        repo_id = repo_id_for_url(repo_url)
        job = IndexJobStore().create_job(repo_id, repo_url, payload.ai_provider)
        message = {
            "job_id": job.job_id,
            "repo_id": repo_id,
            "repo_url": repo_url,
            "ai_provider": payload.ai_provider,
        }
        if INDEX_QUEUE_URL:
            boto3.client("sqs").send_message(
                QueueUrl=INDEX_QUEUE_URL,
                MessageBody=json.dumps(message),
            )
        else:
            background_tasks.add_task(process_index_job, job.job_id, repo_url, payload.ai_provider)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to queue repository indexing: {exc}") from exc

    return RepoIndexResponse(
        job_id=job.job_id,
        repo_id=repo_id,
        repo_url=repo_url,
        ai_provider=payload.ai_provider,
        files_indexed=0,
        chunks_indexed=0,
        status="queued",
    )


@router.get("/jobs/{job_id}", response_model=IndexJobResponse)
def get_index_job(job_id: str) -> IndexJobResponse:
    job = IndexJobStore().get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Indexing job not found.")
    return job
