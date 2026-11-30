from app.api import runtime_routes
from app.main import app
from app.models.schemas import AutoCorrectionPolicyResponse
from app.services.root_cause_analyzer import policy_allows_auto_restart, recommended_action_type
from fastapi.testclient import TestClient


client = TestClient(app)


class FakePolicyStore:
    saved = None

    def project_exists(self, project_id: str) -> bool:
        return project_id == "project-1"

    def get_auto_correction_policy(self, project_id: str):
        return AutoCorrectionPolicyResponse(project_id=project_id)

    def upsert_auto_correction_policy(self, **kwargs):
        self.__class__.saved = kwargs
        return AutoCorrectionPolicyResponse(
            project_id=kwargs["project_id"],
            restart_unhealthy_container_enabled=kwargs["restart_unhealthy_container_enabled"],
            min_confidence=kwargs["min_confidence"],
            max_runs_per_hour=kwargs["max_runs_per_hour"],
            allowed_services=kwargs["allowed_services"],
            require_human_approval=kwargs["require_human_approval"],
        )


def setup_function() -> None:
    FakePolicyStore.saved = None
    runtime_routes.RuntimeStore = FakePolicyStore


def test_get_auto_correction_policy_defaults_off() -> None:
    response = client.get("/api/runtime/projects/project-1/auto-correction-policy")

    assert response.status_code == 200
    assert response.json()["restart_unhealthy_container_enabled"] is False
    assert response.json()["require_human_approval"] is True


def test_save_auto_correction_policy() -> None:
    response = client.put(
        "/api/runtime/projects/project-1/auto-correction-policy",
        json={
            "restart_unhealthy_container_enabled": True,
            "min_confidence": 0.9,
            "max_runs_per_hour": 2,
            "allowed_services": ["svc-1"],
            "require_human_approval": False,
        },
    )

    assert response.status_code == 200
    assert response.json()["restart_unhealthy_container_enabled"] is True
    assert FakePolicyStore.saved["allowed_services"] == ["svc-1"]


def test_policy_blocks_when_human_approval_required() -> None:
    allowed, reason = policy_allows_auto_restart(
        policy={
            "restart_unhealthy_container_enabled": True,
            "require_human_approval": True,
            "min_confidence": 0.8,
            "max_runs_per_hour": 1,
            "allowed_services": [],
        },
        confidence=0.95,
        service_id="svc-1",
        service_name="api",
        target={"agent_id": "agent-1", "container_id": "container-1"},
    )

    assert allowed is False
    assert reason == "Policy requires human approval."


def test_policy_allows_low_risk_restart_when_all_gates_pass() -> None:
    allowed, reason = policy_allows_auto_restart(
        policy={
            "restart_unhealthy_container_enabled": True,
            "require_human_approval": False,
            "min_confidence": 0.8,
            "max_runs_per_hour": 1,
            "allowed_services": ["svc-1"],
        },
        confidence=0.95,
        service_id="svc-1",
        service_name="api",
        target={"agent_id": "agent-1", "container_id": "container-1"},
    )

    assert allowed is True
    assert reason == "Policy allows low-risk restart_container."


def test_recommended_action_parser_is_restart_only() -> None:
    assert recommended_action_type("restart_container") == "restart_container"
    assert recommended_action_type("scale deployment") is None
