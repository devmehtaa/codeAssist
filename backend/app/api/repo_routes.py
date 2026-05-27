from fastapi import APIRouter, HTTPException

from app.db.vector_store import VectorStore
from app.models.schemas import RepoIndexRequest, RepoIndexResponse
from app.services.chunker import chunk_files
from app.services.embedder import EmbeddingService
from app.services.file_loader import load_repository_files
from app.services.repo_cloner import clone_repository


router = APIRouter(prefix="/repos", tags=["repositories"])


@router.post("/index", response_model=RepoIndexResponse)
def index_repository(payload: RepoIndexRequest) -> RepoIndexResponse:
    repo_url = str(payload.repo_url)
    try:
        repo_id, repo_path = clone_repository(repo_url)
        files = load_repository_files(repo_path)
        chunks = chunk_files(repo_id, files)
        VectorStore(embedding_service=EmbeddingService(provider=payload.ai_provider)).replace_repo_chunks(
            repo_id,
            repo_url,
            chunks,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to index repository: {exc}") from exc

    return RepoIndexResponse(
        repo_id=repo_id,
        repo_url=repo_url,
        ai_provider=payload.ai_provider,
        files_indexed=len(files),
        chunks_indexed=len(chunks),
        status="indexed",
    )
