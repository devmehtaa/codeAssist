from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api import agent_routes
from app.core import settings
from app.main import app
from app.models.schemas import AgentHeartbeatResponse


client = TestClient(app)


class FakeRuntimeStore:
    project_exists_value = True
    registered_agent_id = "agent-123"
    heartbeat_seen = None

    def project_exists(self, project_id: str) -> bool:
        return self.project_exists_value

    def register_agent(self, **_kwargs) -> str:
        return self.registered_agent_id

    def update_agent_heartbeat(self, **kwargs):
        self.__class__.heartbeat_seen = kwargs
        if kwargs["agent_id"] == "missing-agent":
            return None
        return AgentHeartbeatResponse(
            agent_id=kwargs["agent_id"],
            status=kwargs["status"],
            containers_seen=kwargs["containers_seen"],
            last_seen_at=kwargs["timestamp"],
            connection_state="connected",
        )


def setup_function() -> None:
    FakeRuntimeStore.project_exists_value = True
    FakeRuntimeStore.heartbeat_seen = None
    settings.AGENT_API_KEY = "test-agent-key"
    agent_routes.RuntimeStore = FakeRuntimeStore


def test_register_agent_with_valid_api_key_returns_agent_id() -> None:
    response = client.post(
        "/api/agents/register",
        headers={"X-Agent-API-Key": "test-agent-key"},
        json={
            "project_id": "project-1",
            "hostname": "docker-host-1",
            "agent_version": "0.1.0",
            "environment": "docker",
        },
    )

    assert response.status_code == 200
    assert response.json() == {"agent_id": "agent-123", "status": "registered"}


def test_register_agent_rejects_invalid_api_key() -> None:
    response = client.post(
        "/api/agents/register",
        headers={"X-Agent-API-Key": "wrong-key"},
        json={
            "project_id": "project-1",
            "hostname": "docker-host-1",
            "agent_version": "0.1.0",
            "environment": "docker",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid agent API key."


def test_heartbeat_updates_agent_last_seen() -> None:
    timestamp = datetime(2026, 6, 14, 12, 0, tzinfo=timezone.utc)
    response = client.post(
        "/api/agents/heartbeat",
        headers={"X-Agent-API-Key": "test-agent-key"},
        json={
            "agent_id": "agent-123",
            "status": "healthy",
            "containers_seen": 5,
            "timestamp": timestamp.isoformat(),
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["agent_id"] == "agent-123"
    assert body["status"] == "healthy"
    assert body["containers_seen"] == 5
    assert body["connection_state"] == "connected"
    assert FakeRuntimeStore.heartbeat_seen == {
        "agent_id": "agent-123",
        "status": "healthy",
        "containers_seen": 5,
        "timestamp": timestamp,
    }
