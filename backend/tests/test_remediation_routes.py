from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api import agent_routes, remediation_routes
from app.core import settings
from app.db.runtime_store import RemediationError
from app.main import app
from app.models.schemas import AgentActionResponse, RemediationActionResponse


client = TestClient(app)


class FakeRemediationStore:
    create_seen = None
    result_seen = None
    actions_seen = None
    create_error: RemediationError | None = None
    result_missing = False

    def create_remediation_action(self, **kwargs):
        self.__class__.create_seen = kwargs
        if self.create_error:
            raise self.create_error
        return _action_response(status="pending")

    def claim_agent_actions(self, **kwargs):
        self.__class__.actions_seen = kwargs
        return [
            AgentActionResponse(
                id="action-1",
                project_id="project-1",
                agent_id=kwargs["agent_id"],
                service_id="svc-1",
                action_type="restart_container",
                status="running",
                payload={"container_id": "container-1"},
            )
        ]

    def record_remediation_result(self, **kwargs):
        self.__class__.result_seen = kwargs
        if self.result_missing:
            return None
        return _action_response(status=kwargs["status"])


def setup_function() -> None:
    FakeRemediationStore.create_seen = None
    FakeRemediationStore.result_seen = None
    FakeRemediationStore.actions_seen = None
    FakeRemediationStore.create_error = None
    FakeRemediationStore.result_missing = False
    settings.AGENT_API_KEY = "test-agent-key"
    remediation_routes.RuntimeStore = FakeRemediationStore
    agent_routes.RuntimeStore = FakeRemediationStore


def test_create_restart_container_action() -> None:
    response = client.post(
        "/api/remediation/actions",
        json={
            "project_id": "project-1",
            "agent_id": "agent-1",
            "service_id": "svc-1",
            "container_id": "container-1",
            "action_type": "restart_container",
            "requested_by": "devm2",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "pending"
    assert FakeRemediationStore.create_seen["container_id"] == "container-1"


def test_create_restart_container_action_enforces_rate_limit_error() -> None:
    FakeRemediationStore.create_error = RemediationError("Restart limit reached for this container.", 429)

    response = client.post(
        "/api/remediation/actions",
        json={
            "project_id": "project-1",
            "agent_id": "agent-1",
            "service_id": "svc-1",
            "container_id": "container-1",
            "action_type": "restart_container",
        },
    )

    assert response.status_code == 429
    assert response.json()["detail"] == "Restart limit reached for this container."


def test_agent_polls_pending_actions_with_api_key() -> None:
    response = client.get(
        "/api/agents/actions?agent_id=agent-1",
        headers={"X-Agent-API-Key": "test-agent-key"},
    )

    assert response.status_code == 200
    assert response.json()[0]["status"] == "running"
    assert response.json()[0]["payload"]["container_id"] == "container-1"
    assert FakeRemediationStore.actions_seen == {"agent_id": "agent-1"}


def test_agent_polls_pending_actions_rejects_invalid_api_key() -> None:
    response = client.get(
        "/api/agents/actions?agent_id=agent-1",
        headers={"X-Agent-API-Key": "wrong-key"},
    )

    assert response.status_code == 401


def test_agent_reports_action_result() -> None:
    response = client.post(
        "/api/remediation/actions/action-1/result",
        headers={"X-Agent-API-Key": "test-agent-key"},
        json={
            "agent_id": "agent-1",
            "status": "succeeded",
            "result": "Restarted container api.",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "succeeded"
    assert FakeRemediationStore.result_seen["action_id"] == "action-1"
    assert FakeRemediationStore.result_seen["agent_id"] == "agent-1"


def test_agent_reports_action_result_rejects_invalid_api_key() -> None:
    response = client.post(
        "/api/remediation/actions/action-1/result",
        headers={"X-Agent-API-Key": "wrong-key"},
        json={
            "agent_id": "agent-1",
            "status": "failed",
            "error": "not found",
        },
    )

    assert response.status_code == 401


def _action_response(status: str) -> RemediationActionResponse:
    now = datetime(2026, 6, 14, 12, 0, tzinfo=timezone.utc)
    return RemediationActionResponse(
        id="action-1",
        project_id="project-1",
        agent_id="agent-1",
        service_id="svc-1",
        action_type="restart_container",
        status=status,
        payload={"container_id": "container-1"},
        created_at=now,
        updated_at=now,
    )
