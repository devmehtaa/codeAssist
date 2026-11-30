from dataclasses import dataclass
from typing import Any

from app.db.runtime_store import RuntimeStore


@dataclass(frozen=True)
class IncidentFinding:
    issue_type: str
    severity: str
    title: str
    summary: str
    service_id: str | None
    agent_id: str | None
    symptoms: dict[str, Any]


class RuntimeIncidentDetector:
    def __init__(self, store: RuntimeStore | None = None) -> None:
        self.store = store or RuntimeStore()

    def detect(self, project_id: str, agent_id: str) -> list[IncidentFinding]:
        findings = [
            *self._detect_container_status(project_id, agent_id),
            *self._detect_restart_spikes(project_id, agent_id),
            *self._detect_repeated_error_logs(project_id, agent_id),
            *self._detect_cpu_pressure(project_id, agent_id),
        ]

        for finding in findings:
            result = self.store.create_incident_if_absent(
                project_id=project_id,
                service_id=finding.service_id,
                agent_id=finding.agent_id,
                issue_type=finding.issue_type,
                severity=finding.severity,
                title=finding.title,
                summary=finding.summary,
                symptoms=finding.symptoms,
            )
            incident_id, created = _incident_result(result)
            if created:
                self._analyze_root_cause(incident_id)
        return findings

    def _analyze_root_cause(self, incident_id: str) -> None:
        try:
            from app.services.root_cause_analyzer import RootCauseAnalyzer

            RootCauseAnalyzer(store=self.store).analyze(incident_id)
        except Exception as exc:
            print(f"Root-cause analysis failed for incident {incident_id}: {exc}")

    def _detect_container_status(self, project_id: str, agent_id: str) -> list[IncidentFinding]:
        findings: list[IncidentFinding] = []
        for row in self.store.find_unhealthy_container_statuses(project_id=project_id, agent_id=agent_id):
            status_value = row.get("status") or row.get("state") or "unknown"
            findings.append(
                IncidentFinding(
                    issue_type="container_status_unhealthy",
                    severity="high",
                    title=f"Container {row.get('container_name') or row.get('container_id')} is {status_value}",
                    summary="Container status is exited or restarting.",
                    service_id=row.get("service_id"),
                    agent_id=row.get("agent_id"),
                    symptoms={
                        "container_id": row.get("container_id"),
                        "container_name": row.get("container_name"),
                        "status": row.get("status"),
                        "state": row.get("state"),
                        "captured_at": _stringify(row.get("captured_at")),
                    },
                )
            )
        return findings

    def _detect_restart_spikes(self, project_id: str, agent_id: str) -> list[IncidentFinding]:
        findings: list[IncidentFinding] = []
        for row in self.store.find_restart_spikes(project_id=project_id, agent_id=agent_id):
            findings.append(
                IncidentFinding(
                    issue_type="restart_spike",
                    severity="high",
                    title=f"Container {row.get('container_name') or row.get('container_id')} restarted repeatedly",
                    summary="Restart count increased by 3 or more within 10 minutes.",
                    service_id=row.get("service_id"),
                    agent_id=row.get("agent_id"),
                    symptoms={
                        "container_id": row.get("container_id"),
                        "container_name": row.get("container_name"),
                        "restart_delta": row.get("restart_delta"),
                        "window_minutes": 10,
                    },
                )
            )
        return findings

    def _detect_repeated_error_logs(self, project_id: str, agent_id: str) -> list[IncidentFinding]:
        findings: list[IncidentFinding] = []
        for row in self.store.find_repeated_error_logs(project_id=project_id, agent_id=agent_id):
            findings.append(
                IncidentFinding(
                    issue_type="repeated_error_logs",
                    severity="medium",
                    title=f"Repeated errors in {row.get('container_name') or row.get('container_id')}",
                    summary="Logs contain repeated ERROR, Exception, or Traceback messages.",
                    service_id=row.get("service_id"),
                    agent_id=row.get("agent_id"),
                    symptoms={
                        "container_id": row.get("container_id"),
                        "container_name": row.get("container_name"),
                        "error_count": row.get("error_count"),
                        "sample_messages": row.get("sample_messages") or [],
                        "window_minutes": 10,
                    },
                )
            )
        return findings

    def _detect_cpu_pressure(self, project_id: str, agent_id: str) -> list[IncidentFinding]:
        findings: list[IncidentFinding] = []
        for row in self.store.find_cpu_pressure(project_id=project_id, agent_id=agent_id):
            findings.append(
                IncidentFinding(
                    issue_type="cpu_pressure",
                    severity="medium",
                    title=f"High CPU in {row.get('container_name') or row.get('container_id')}",
                    summary="CPU stayed above 90% for at least 5 minutes.",
                    service_id=row.get("service_id"),
                    agent_id=row.get("agent_id"),
                    symptoms={
                        "container_id": row.get("container_id"),
                        "container_name": row.get("container_name"),
                        "min_cpu_percent": row.get("min_cpu_percent"),
                        "max_cpu_percent": row.get("max_cpu_percent"),
                        "window_minutes": 5,
                    },
                )
            )
        return findings


def _stringify(value: object) -> str | None:
    return str(value) if value is not None else None


def _incident_result(result: object) -> tuple[str, bool]:
    if isinstance(result, tuple) and len(result) == 2:
        return str(result[0]), bool(result[1])
    return str(result), True
