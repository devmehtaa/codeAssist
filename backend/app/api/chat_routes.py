from fastapi import APIRouter, HTTPException

from app.models.schemas import ChatRequest, ChatResponse
from app.services.answer_generator import AnswerGenerator
from app.services.retriever import CodeRetriever


router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest) -> ChatResponse:
    if not payload.question.strip():
        raise HTTPException(status_code=400, detail="Question is required.")

    sources = CodeRetriever(provider=payload.ai_provider).retrieve(
        repo_id=payload.repo_id,
        question=payload.question,
        top_k=payload.top_k,
    )
    answer = AnswerGenerator(provider=payload.ai_provider).answer(payload.question, sources)
    return ChatResponse(answer=answer, sources=sources)
