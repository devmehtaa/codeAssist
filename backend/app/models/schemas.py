from typing import Literal

from pydantic import BaseModel, HttpUrl


AiProvider = Literal["openai", "llama"]
IndexJobStatus = Literal["queued", "running", "indexed", "failed"]


class RepoIndexRequest(BaseModel):
    repo_url: HttpUrl
    ai_provider: AiProvider = "openai"


class RepoIndexResponse(BaseModel):
    job_id: str
    repo_id: str
    repo_url: str
    ai_provider: AiProvider
    files_indexed: int
    chunks_indexed: int
    status: str


class IndexJobResponse(BaseModel):
    job_id: str
    repo_id: str
    repo_url: str
    ai_provider: AiProvider
    status: IndexJobStatus
    progress: int
    files_indexed: int
    chunks_indexed: int
    failed_files: int
    error: str | None = None


class ChatRequest(BaseModel):
    repo_id: str
    question: str
    ai_provider: AiProvider = "openai"
    top_k: int = 6


class SourceChunk(BaseModel):
    file_path: str
    language: str
    start_line: int
    end_line: int
    content: str
    score: float | None = None


class ChatResponse(BaseModel):
    answer: str
    sources: list[SourceChunk]
