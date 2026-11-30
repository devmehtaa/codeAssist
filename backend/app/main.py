from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.agent_routes import router as agent_router
from app.api.chat_routes import router as chat_router
from app.api.remediation_routes import router as remediation_router
from app.api.repo_routes import router as repo_router
from app.api.runtime_routes import router as runtime_router
from app.api.telemetry_routes import router as telemetry_router
from app.core.settings import ALLOWED_ORIGINS


app = FastAPI(title="Codebase Assistant API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(repo_router)
app.include_router(chat_router)
app.include_router(agent_router)
app.include_router(telemetry_router)
app.include_router(runtime_router)
app.include_router(remediation_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
