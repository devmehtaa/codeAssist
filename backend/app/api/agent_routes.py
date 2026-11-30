import hashlib
import secrets

from fastapi import APIRouter, Header, HTTPException, status

from app.core import settings
from app.db.runtime_store import RuntimeStore
from app.models.schemas import (
    AgentActionResponse,
    AgentHeartbeatRequest,
    AgentHeartbeatResponse,
    AgentRegisterRequest,
    AgentRegisterResponse,
)


router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.post("/register", response_model=AgentRegisterResponse)
def register_agent(
    payload: AgentRegisterRequest,
    x_agent_api_key: str = Header(default=""),
) -> AgentRegisterResponse:
    _validate_agent_api_key(x_agent_api_key)

    store = RuntimeStore()
    if not store.project_exists(payload.project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    agent_id = store.register_agent(
        project_id=payload.project_id,
        hostname=payload.hostname,
        agent_version=payload.agent_version,
        environment=payload.environment,
        agent_key_hash=_hash_api_key(x_agent_api_key),
    )
    return AgentRegisterResponse(agent_id=agent_id, status="registered")


@router.post("/heartbeat", response_model=AgentHeartbeatResponse)
def agent_heartbeat(
    payload: AgentHeartbeatRequest,
    x_agent_api_key: str = Header(default=""),
) -> AgentHeartbeatResponse:
    _validate_agent_api_key(x_agent_api_key)

    heartbeat = RuntimeStore().update_agent_heartbeat(
        agent_id=payload.agent_id,
        status=payload.status,
        containers_seen=payload.containers_seen,
        timestamp=payload.timestamp,
    )
    if heartbeat is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found.")
    return heartbeat


@router.get("/actions", response_model=list[AgentActionResponse])
def poll_agent_actions(
    agent_id: str,
    x_agent_api_key: str = Header(default=""),
) -> list[AgentActionResponse]:
    _validate_agent_api_key(x_agent_api_key)
    return RuntimeStore().claim_agent_actions(agent_id=agent_id)


def _validate_agent_api_key(api_key: str) -> None:
    configured_key = settings.AGENT_API_KEY
    if not configured_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Agent API key is not configured.",
        )
    if not secrets.compare_digest(api_key, configured_key):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid agent API key.")


def _hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()
