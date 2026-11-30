from datetime import datetime, timezone

from app.models.schemas import SourceChunk
from app.services.root_cause_analyzer import RootCauseAnalyzer, build_code_query, summarize_logs


class FakeRootCauseStore:
    def __init__(self) -> None:
        self.saved = None

    def get_incident_for_rca(self, incident_id: str):
        return {
            "id": incident_id,
            "project_id": "project-1",
            "service_id": "svc-1",
            "agent_id": "agent-1",
            "severity": "high",
            "status": "open",
            "title": "Container api is restarting",
            "summary": "Container status is restarting.",
            "detection_rule": "container_status_unhealthy",
            "symptoms": {"container_name": "api"},
            "service_name": "api",
            "container_name": "api",
            "agent_host_name": "host-1",
        }

    def get_recent_logs_for_service(self, **_kwargs):
        timestamp = datetime(2026, 6, 14, 12, 0, tzinfo=timezone.utc)
        return [
            {
                "container_id": "abc",
                "level": "error",
                "message": "ERROR failed in app/main.py line 42 user_id=123",
                "log_timestamp": timestamp,
            },
            {
                "container_id": "abc",
                "level": "error",
                "message": "ERROR failed in app/main.py line 43 user_id=456",
                "log_timestamp": timestamp,
            },
        ]

    def get_recent_metrics_for_service(self, **_kwargs):
        return {"sample_count": 2, "max_cpu_percent": 93.5}

    def get_recent_snapshots_for_service(self, **_kwargs):
        return [{"container_id": "abc", "status": "restarting", "restart_count": 4}]

    def get_service_repo_mappings(self, **_kwargs):
        return []

    def upsert_root_cause_report(self, **kwargs):
        self.saved = kwargs
        return "report-1"


class FakeRetriever:
    def retrieve(self, *, repo_id: str, question: str, top_k: int):
        assert repo_id == "repo-1"
        assert "app/main.py" in question
        return [
            SourceChunk(
                file_path="app/main.py",
                language="python",
                start_line=1,
                end_line=20,
                content="def handler(): pass",
                score=0.91,
            )
        ]


class FakeMappedStore(FakeRootCauseStore):
    def get_service_repo_mappings(self, **_kwargs):
        return [{"repo_id": "repo-1", "service_id": "svc-1"}]


def test_summarize_logs_dedupes_repeated_messages() -> None:
    timestamp = datetime(2026, 6, 14, 12, 0, tzinfo=timezone.utc)
    summary = summarize_logs(
        [
            {"message": "ERROR order 123 failed", "log_timestamp": timestamp},
            {"message": "ERROR order 456 failed", "log_timestamp": timestamp},
            {"message": "Traceback in app/main.py", "log_timestamp": timestamp},
        ]
    )

    assert summary[0]["count"] == 2
    assert "ERROR order" in summary[0]["message"]
    assert len(summary) == 2


def test_fallback_report_is_saved_when_openai_key_missing(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    store = FakeRootCauseStore()

    report = RootCauseAnalyzer(store=store).analyze("incident-1")

    assert report["report_id"] == "report-1"
    assert store.saved["incident_id"] == "incident-1"
    assert store.saved["model"] == "fallback:no-openai-key"
    assert store.saved["recommended_runtime_action"]
    assert store.saved["evidence"][0]["type"] == "runtime_logs"


def test_repo_mapping_retrieves_relevant_code_chunks(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    store = FakeMappedStore()

    RootCauseAnalyzer(store=store, retriever=FakeRetriever()).analyze("incident-1")

    assert store.saved["relevant_files"][0]["file_path"] == "app/main.py"
    assert store.saved["suggested_code_fix_summary"]


def test_code_query_includes_stack_trace_filenames() -> None:
    query = build_code_query(
        {"service_name": "api", "title": "Traceback found"},
        [{"message": 'Traceback File "app/main.py", line 5, in handler'}],
    )

    assert "api" in query
    assert "app/main.py" in query
