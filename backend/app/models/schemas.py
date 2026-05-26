from pydantic import BaseModel, HttpUrl


class RepoIndexRequest(BaseModel):
    repo_url: HttpUrl


class RepoIndexResponse(BaseModel):
    repo_id: str
    repo_url: str
    files_indexed: int
    chunks_indexed: int
    status: str


class ChatRequest(BaseModel):
    repo_id: str
    question: str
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
