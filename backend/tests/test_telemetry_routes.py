from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api import telemetry_routes
from app.core import settings
from app.main import app


client = TestClient(app)


class FakeRuntimeStore:
    project_exists_value = True
    agent_belongs_value = True
    snapshots_seen = None
    logs_seen = None
    metrics_seen = None

    def project_exists(self, project_id: str) -> bool:
        return self.project_exists_value

    def agent_belongs_to_project(self, agent_id: str, project_id: str) -> bool:
        return self.agent_belongs_value

    def ingest_container_snapshots(self, **kwargs) -> int:
        self.__class__.snapshots_seen = kwargs
        return len(kwargs["containers"])

    def ingest_runtime_logs(self, **kwargs) -> tuple[int, int]:
        self.__class__.logs_seen = kwargs
        return 2, 1

    def ingest_runtime_metrics(self, **kwargs) -> int:
        self.__class__.metrics_seen = kwargs
        return len(kwargs["metrics"])

    def find_unhealthy_container_statuses(self, **_kwargs):
        return []

    def find_restart_spikes(self, **_kwargs):
        return []

    def find_repeated_error_logs(self, **_kwargs):
        return []

    def find_cpu_pressure(self, **_kwargs):
        return []

    def create_incident_if_absent(self, **_kwargs):
        return "incident-1"


def setup_function() -> None:
    FakeRuntimeStore.project_exists_value = True
    FakeRuntimeStore.agent_belongs_value = True
    FakeRuntimeStore.snapshots_seen = None
    FakeRuntimeStore.logs_seen = None
    FakeRuntimeStore.metrics_seen = None
    settings.AGENT_API_KEY = "test-agent-key"
    telemetry_routes.RuntimeStore = FakeRuntimeStore
    telemetry_routes.MAX_LOG_LINES_PER_REQUEST = 10_000


def test_ingest_container_snapshots_accepts_valid_payload() -> None:
    timestamp = datetime(2026, 6, 14, 12, 0, tzinfo=timezone.utc).isoformat()
    response = client.post(
        "/api/telemetry/containers",
        headers={"X-Agent-API-Key": "test-agent-key"},
        json={
            "project_id": "project-1",
            "agent_id": "agent-1",
            "timestamp": timestamp,
            "containers": [
                {
                    "container_id": "abc",
                    "container_name": "api",
                    "image": "codeassist-api:latest",
                    "state": "running",
                    "status": "running",
                    "restart_count": 0,
                    "labels": {"app": "codeassist"},
                    "ports": {},
                    "captured_at": timestamp,
                }
            ],
        },
    )

    assert response.status_code == 200
    assert response.json() == {"accepted": 1, "skipped": 0}
    assert FakeRuntimeStore.snapshots_seen["project_id"] == "project-1"
    assert FakeRuntimeStore.snapshots_seen["agent_id"] == "agent-1"


def test_ingest_rejects_invalid_api_key() -> None:
    timestamp = datetime(2026, 6, 14, 12, 0, tzinfo=timezone.utc).isoformat()
    response = client.post(
        "/api/telemetry/metrics",
        headers={"X-Agent-API-Key": "wrong-key"},
        json={
            "project_id": "project-1",
            "agent_id": "agent-1",
            "timestamp": timestamp,
            "metrics": [],
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid agent API key."


def test_ingest_metrics_accepts_valid_payload() -> None:
    timestamp = datetime(2026, 6, 14, 12, 0, tzinfo=timezone.utc).isoformat()
    response = client.post(
        "/api/telemetry/metrics",
        headers={"X-Agent-API-Key": "test-agent-key"},
        json={
            "project_id": "project-1",
            "agent_id": "agent-1",
            "timestamp": timestamp,
            "metrics": [
                {
                    "container_id": "abc",
                    "container_name": "api",
                    "cpu_percent": 42.5,
                    "memory_usage_bytes": 1024,
                    "metric_timestamp": timestamp,
                }
            ],
        },
    )

    assert response.status_code == 200
    assert response.json() == {"accepted": 1, "skipped": 0}
    assert FakeRuntimeStore.metrics_seen["metrics"][0].cpu_percent == 42.5


def test_ingest_rejects_agent_from_different_project() -> None:
    FakeRuntimeStore.agent_belongs_value = False
    timestamp = datetime(2026, 6, 14, 12, 0, tzinfo=timezone.utc).isoformat()
    response = client.post(
        "/api/telemetry/logs",
        headers={"X-Agent-API-Key": "test-agent-key"},
        json={
            "project_id": "project-1",
            "agent_id": "agent-1",
            "timestamp": timestamp,
            "batches": [],
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Agent not found for project."


def test_ingest_logs_returns_accepted_and_skipped_counts() -> None:
    timestamp = datetime(2026, 6, 14, 12, 0, tzinfo=timezone.utc).isoformat()
    response = client.post(
        "/api/telemetry/logs",
        headers={"X-Agent-API-Key": "test-agent-key"},
        json={
            "project_id": "project-1",
            "agent_id": "agent-1",
            "timestamp": timestamp,
            "batches": [
                {
                    "container_id": "abc",
                    "container_name": "api",
                    "lines": ["started", "ready", "ready"],
                    "captured_at": timestamp,
                }
            ],
        },
    )

    assert response.status_code == 200
    assert response.json() == {"accepted": 2, "skipped": 1}
    assert FakeRuntimeStore.logs_seen["batches"][0].container_name == "api"


def test_ingest_logs_rejects_oversized_line_count() -> None:
    telemetry_routes.MAX_LOG_LINES_PER_REQUEST = 2
    timestamp = datetime(2026, 6, 14, 12, 0, tzinfo=timezone.utc).isoformat()
    response = client.post(
        "/api/telemetry/logs",
        headers={"X-Agent-API-Key": "test-agent-key"},
        json={
            "project_id": "project-1",
            "agent_id": "agent-1",
            "timestamp": timestamp,
            "batches": [
                {
                    "container_id": "abc",
                    "container_name": "api",
                    "lines": ["one", "two", "three"],
                    "captured_at": timestamp,
                }
            ],
        },
    )

    assert response.status_code == 413
