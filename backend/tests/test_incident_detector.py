from app.services.incident_detector import RuntimeIncidentDetector


class FakeIncidentStore:
    def __init__(
        self,
        *,
        unhealthy=None,
        restart_spikes=None,
        error_logs=None,
        cpu_pressure=None,
    ) -> None:
        self.unhealthy = unhealthy or []
        self.restart_spikes = restart_spikes or []
        self.error_logs = error_logs or []
        self.cpu_pressure = cpu_pressure or []
        self.created = []

    def find_unhealthy_container_statuses(self, *, project_id: str, agent_id: str):
        return self.unhealthy

    def find_restart_spikes(self, *, project_id: str, agent_id: str):
        return self.restart_spikes

    def find_repeated_error_logs(self, *, project_id: str, agent_id: str):
        return self.error_logs

    def find_cpu_pressure(self, *, project_id: str, agent_id: str):
        return self.cpu_pressure

    def create_incident_if_absent(self, **kwargs):
        self.created.append(kwargs)
        return "incident-1", True

    def get_incident_for_rca(self, incident_id: str):
        return None


def test_detects_exited_or_restarting_container() -> None:
    store = FakeIncidentStore(
        unhealthy=[
            {
                "service_id": "svc-1",
                "agent_id": "agent-1",
                "container_id": "abc",
                "container_name": "api",
                "status": "exited",
                "state": "exited",
                "captured_at": "2026-06-14T12:00:00Z",
            }
        ]
    )

    findings = RuntimeIncidentDetector(store=store).detect("project-1", "agent-1")

    assert len(findings) == 1
    assert store.created[0]["issue_type"] == "container_status_unhealthy"
    assert store.created[0]["severity"] == "high"
    assert store.created[0]["symptoms"]["status"] == "exited"


def test_detects_restart_count_increase_by_three_within_window() -> None:
    store = FakeIncidentStore(
        restart_spikes=[
            {
                "service_id": "svc-1",
                "agent_id": "agent-1",
                "container_id": "abc",
                "container_name": "api",
                "restart_delta": 3,
            }
        ]
    )

    RuntimeIncidentDetector(store=store).detect("project-1", "agent-1")

    assert store.created[0]["issue_type"] == "restart_spike"
    assert store.created[0]["symptoms"]["restart_delta"] == 3


def test_detects_repeated_error_logs() -> None:
    store = FakeIncidentStore(
        error_logs=[
            {
                "service_id": "svc-1",
                "agent_id": "agent-1",
                "container_id": "abc",
                "container_name": "api",
                "error_count": 4,
                "sample_messages": ["ERROR failed", "Exception raised"],
            }
        ]
    )

    RuntimeIncidentDetector(store=store).detect("project-1", "agent-1")

    assert store.created[0]["issue_type"] == "repeated_error_logs"
    assert store.created[0]["severity"] == "medium"
    assert store.created[0]["symptoms"]["error_count"] == 4


def test_detects_cpu_above_ninety_for_five_minutes() -> None:
    store = FakeIncidentStore(
        cpu_pressure=[
            {
                "service_id": "svc-1",
                "agent_id": "agent-1",
                "container_id": "abc",
                "container_name": "api",
                "min_cpu_percent": 91.5,
                "max_cpu_percent": 98.0,
            }
        ]
    )

    RuntimeIncidentDetector(store=store).detect("project-1", "agent-1")

    assert store.created[0]["issue_type"] == "cpu_pressure"
    assert store.created[0]["summary"] == "CPU stayed above 90% for at least 5 minutes."
    assert store.created[0]["symptoms"]["min_cpu_percent"] == 91.5
