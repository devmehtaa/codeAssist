import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from psycopg import connect
from psycopg.rows import dict_row

from app.core.settings import DATABASE_URL
from app.models.schemas import (
    AgentHeartbeatResponse,
    AgentHeartbeatStatus,
    AgentActionResponse,
    AutoCorrectionPolicyResponse,
    ContainerSnapshotIn,
    RemediationActionResponse,
    RuntimeAgentResponse,
    RuntimeIncidentResponse,
    RuntimeLogResponse,
    RuntimeLogBatchIn,
    RuntimeMetricIn,
    RuntimeProjectResponse,
    RuntimeServiceDetailResponse,
    RuntimeServiceResponse,
    ServiceRepoMappingResponse,
)


RUNTIME_TABLES = (
    "projects",
    "agents",
    "services",
    "service_repo_mappings",
    "container_snapshots",
    "runtime_logs",
    "runtime_metrics",
    "incidents",
    "root_cause_reports",
    "remediation_policies",
    "remediation_actions",
    "audit_logs",
)


class RemediationError(ValueError):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


class RuntimeStore:
    def __init__(self) -> None:
        self._ensure_schema()

    def verify_schema(self) -> list[str]:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                        AND table_name = ANY(%s)
                    """,
                    (list(RUNTIME_TABLES),),
                )
                existing = {row["table_name"] for row in cursor.fetchall()}
        return [table for table in RUNTIME_TABLES if table not in existing]

    def list_projects(self) -> list[RuntimeProjectResponse]:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id, name, description, created_at, updated_at
                    FROM projects
                    ORDER BY updated_at DESC, created_at DESC
                    """
                )
                return [RuntimeProjectResponse(**row) for row in cursor.fetchall()]

    def list_project_agents(self, project_id: str) -> list[RuntimeAgentResponse]:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        id,
                        project_id,
                        name,
                        host_name,
                        version,
                        environment,
                        status,
                        containers_seen,
                        last_seen_at
                    FROM agents
                    WHERE incidents.project_id = %s
                    ORDER BY last_seen_at DESC NULLS LAST, created_at DESC
                    """,
                    (project_id,),
                )
                rows = cursor.fetchall()
        return [
            RuntimeAgentResponse(
                **row,
                connection_state=connection_state_for_last_seen(row["last_seen_at"]),
            )
            for row in rows
        ]

    def list_project_services(self, project_id: str) -> list[RuntimeServiceResponse]:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    WITH latest_snapshots AS (
                        SELECT DISTINCT ON (service_id)
                            service_id,
                            agent_id,
                            container_id,
                            status,
                            health_status,
                            restart_count,
                            captured_at
                        FROM container_snapshots
                        WHERE project_id = %s AND service_id IS NOT NULL
                        ORDER BY service_id, captured_at DESC
                    ),
                    latest_metrics AS (
                        SELECT DISTINCT ON (service_id)
                            service_id,
                            cpu_percent,
                            memory_usage_bytes,
                            memory_limit_bytes,
                            metric_timestamp
                        FROM runtime_metrics
                        WHERE project_id = %s AND service_id IS NOT NULL
                        ORDER BY service_id, metric_timestamp DESC
                    )
                    SELECT
                        services.id,
                        services.project_id,
                        services.name,
                        services.environment,
                        services.image,
                        services.container_name,
                        latest_snapshots.status AS latest_status,
                        latest_snapshots.health_status AS latest_health_status,
                        latest_snapshots.restart_count AS latest_restart_count,
                        latest_metrics.cpu_percent AS latest_cpu_percent,
                        latest_metrics.memory_usage_bytes AS latest_memory_usage_bytes,
                        latest_metrics.memory_limit_bytes AS latest_memory_limit_bytes,
                        latest_snapshots.agent_id AS latest_agent_id,
                        latest_snapshots.container_id AS latest_container_id,
                        GREATEST(latest_snapshots.captured_at, latest_metrics.metric_timestamp) AS last_seen_at
                    FROM services
                    LEFT JOIN latest_snapshots ON latest_snapshots.service_id = services.id
                    LEFT JOIN latest_metrics ON latest_metrics.service_id = services.id
                    WHERE services.project_id = %s
                    ORDER BY last_seen_at DESC NULLS LAST, services.updated_at DESC
                    """,
                    (project_id, project_id, project_id),
                )
                return [RuntimeServiceResponse(**row) for row in cursor.fetchall()]

    def get_service_detail(
        self,
        *,
        project_id: str,
        service_id: str,
        log_limit: int = 50,
    ) -> RuntimeServiceDetailResponse | None:
        services = [service for service in self.list_project_services(project_id) if service.id == service_id]
        if not services:
            return None

        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id, message, level, log_timestamp
                    FROM runtime_logs
                    WHERE project_id = %s AND service_id = %s
                    ORDER BY log_timestamp DESC
                    LIMIT %s
                    """,
                    (project_id, service_id, log_limit),
                )
                logs = [RuntimeLogResponse(**row) for row in cursor.fetchall()]
        mapping = self.get_service_repo_mapping(project_id=project_id, service_id=service_id)
        return RuntimeServiceDetailResponse(service=services[0], recent_logs=logs, repo_mapping=mapping)

    def list_project_incidents(self, project_id: str) -> list[RuntimeIncidentResponse]:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    WITH latest_reports AS (
                        SELECT DISTINCT ON (incident_id)
                            incident_id,
                            recommended_runtime_action,
                            confidence
                        FROM root_cause_reports
                        WHERE project_id = %s
                        ORDER BY incident_id, updated_at DESC
                    ),
                    latest_snapshots AS (
                        SELECT DISTINCT ON (service_id)
                            service_id,
                            agent_id,
                            container_id
                        FROM container_snapshots
                        WHERE project_id = %s
                        ORDER BY service_id, captured_at DESC
                    )
                    SELECT
                        incidents.id,
                        incidents.project_id,
                        incidents.service_id,
                        incidents.severity,
                        incidents.status,
                        incidents.title,
                        incidents.summary,
                        latest_reports.recommended_runtime_action,
                        latest_reports.confidence AS root_cause_confidence,
                        latest_snapshots.agent_id AS latest_agent_id,
                        latest_snapshots.container_id AS latest_container_id,
                        incidents.created_at,
                        incidents.updated_at
                    FROM incidents
                    LEFT JOIN latest_reports ON latest_reports.incident_id = incidents.id
                    LEFT JOIN latest_snapshots ON latest_snapshots.service_id = incidents.service_id
                    WHERE project_id = %s
                    ORDER BY incidents.created_at DESC
                    """,
                    (project_id, project_id, project_id),
                )
                return [RuntimeIncidentResponse(**row) for row in cursor.fetchall()]

    def find_unhealthy_container_statuses(self, *, project_id: str, agent_id: str) -> list[dict]:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT DISTINCT ON (container_id)
                        project_id,
                        agent_id,
                        service_id,
                        container_id,
                        container_name,
                        state,
                        status,
                        captured_at
                    FROM container_snapshots
                    WHERE project_id = %s
                        AND agent_id = %s
                        AND lower(COALESCE(status, state, '')) IN ('exited', 'restarting')
                    ORDER BY container_id, captured_at DESC
                    """,
                    (project_id, agent_id),
                )
                return list(cursor.fetchall())

    def find_restart_spikes(self, *, project_id: str, agent_id: str) -> list[dict]:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        service_id,
                        agent_id,
                        container_id,
                        max(container_name) AS container_name,
                        max(restart_count) - min(restart_count) AS restart_delta
                    FROM container_snapshots
                    WHERE project_id = %s
                        AND agent_id = %s
                        AND captured_at >= now() - interval '10 minutes'
                    GROUP BY service_id, agent_id, container_id
                    HAVING max(restart_count) - min(restart_count) >= 3
                    """,
                    (project_id, agent_id),
                )
                return list(cursor.fetchall())

    def find_repeated_error_logs(self, *, project_id: str, agent_id: str) -> list[dict]:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        service_id,
                        agent_id,
                        container_id,
                        count(*) AS error_count,
                        (array_agg(message ORDER BY log_timestamp DESC))[1:5] AS sample_messages
                    FROM runtime_logs
                    WHERE project_id = %s
                        AND agent_id = %s
                        AND log_timestamp >= now() - interval '10 minutes'
                        AND message ~* '(ERROR|Exception|Traceback)'
                    GROUP BY service_id, agent_id, container_id
                    HAVING count(*) >= 3
                    """,
                    (project_id, agent_id),
                )
                return list(cursor.fetchall())

    def find_cpu_pressure(self, *, project_id: str, agent_id: str) -> list[dict]:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        service_id,
                        agent_id,
                        container_id,
                        min(cpu_percent) AS min_cpu_percent,
                        max(cpu_percent) AS max_cpu_percent
                    FROM runtime_metrics
                    WHERE project_id = %s
                        AND agent_id = %s
                        AND metric_timestamp >= now() - interval '6 minutes'
                        AND cpu_percent IS NOT NULL
                    GROUP BY service_id, agent_id, container_id
                    HAVING min(cpu_percent) > 90
                        AND extract(epoch FROM max(metric_timestamp) - min(metric_timestamp)) >= 300
                    """,
                    (project_id, agent_id),
                )
                return list(cursor.fetchall())

    def create_incident_if_absent(
        self,
        *,
        project_id: str,
        service_id: str | None,
        agent_id: str | None,
        issue_type: str,
        severity: str,
        title: str,
        summary: str,
        symptoms: dict,
    ) -> tuple[str, bool]:
        incident_id = str(uuid4())
        symptoms_literal = _json_literal(symptoms)
        with connect(DATABASE_URL) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id
                    FROM incidents
                    WHERE project_id = %s
                        AND service_id IS NOT DISTINCT FROM %s
                        AND detection_rule = %s
                        AND status = 'open'
                    LIMIT 1
                    """,
                    (project_id, service_id, issue_type),
                )
                existing = cursor.fetchone()
                if existing:
                    cursor.execute(
                        """
                        UPDATE incidents
                        SET
                            last_seen_at = now(),
                            summary = %s,
                            symptoms = %s::jsonb,
                            metadata = jsonb_set(metadata, '{symptoms}', %s::jsonb, true),
                            updated_at = now()
                        WHERE id = %s
                        """,
                        (summary, symptoms_literal, symptoms_literal, existing[0]),
                    )
                    return str(existing[0]), False

                cursor.execute(
                    """
                    INSERT INTO incidents (
                        id,
                        project_id,
                        service_id,
                        agent_id,
                        severity,
                        status,
                        title,
                        summary,
                        detection_rule,
                        symptoms,
                        metadata
                    )
                    VALUES (%s, %s, %s, %s, %s, 'open', %s, %s, %s, %s::jsonb, jsonb_build_object('symptoms', %s::jsonb))
                    """,
                    (
                        incident_id,
                        project_id,
                        service_id,
                        agent_id,
                        severity,
                        title,
                        summary,
                        issue_type,
                        symptoms_literal,
                        symptoms_literal,
                    ),
                )
        return incident_id, True

    def get_incident_for_rca(self, incident_id: str) -> dict | None:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        incidents.id,
                        incidents.project_id,
                        incidents.service_id,
                        incidents.agent_id,
                        incidents.severity,
                        incidents.status,
                        incidents.title,
                        incidents.summary,
                        incidents.detection_rule,
                        incidents.symptoms,
                        incidents.created_at,
                        services.name AS service_name,
                        services.container_name,
                        agents.host_name AS agent_host_name
                    FROM incidents
                    LEFT JOIN services ON services.id = incidents.service_id
                    LEFT JOIN agents ON agents.id = incidents.agent_id
                    WHERE incidents.id = %s
                    """,
                    (incident_id,),
                )
                row = cursor.fetchone()
        return dict(row) if row else None

    def get_recent_logs_for_service(self, *, project_id: str, service_id: str | None, limit: int = 200) -> list[dict]:
        if service_id is None:
            return []
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id, container_id, stream, level, message, log_timestamp
                    FROM runtime_logs
                    WHERE project_id = %s AND service_id = %s
                    ORDER BY log_timestamp DESC
                    LIMIT %s
                    """,
                    (project_id, service_id, limit),
                )
                return [dict(row) for row in cursor.fetchall()]

    def get_recent_metrics_for_service(self, *, project_id: str, service_id: str | None) -> dict:
        if service_id is None:
            return {}
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        count(*) AS sample_count,
                        min(metric_timestamp) AS first_seen_at,
                        max(metric_timestamp) AS last_seen_at,
                        avg(cpu_percent) AS avg_cpu_percent,
                        max(cpu_percent) AS max_cpu_percent,
                        avg(memory_usage_bytes) AS avg_memory_usage_bytes,
                        max(memory_usage_bytes) AS max_memory_usage_bytes,
                        max(memory_limit_bytes) AS memory_limit_bytes,
                        max(pids) AS max_pids
                    FROM runtime_metrics
                    WHERE project_id = %s
                        AND service_id = %s
                        AND metric_timestamp >= now() - interval '15 minutes'
                    """,
                    (project_id, service_id),
                )
                row = cursor.fetchone()
        return dict(row) if row else {}

    def get_recent_snapshots_for_service(self, *, project_id: str, service_id: str | None, limit: int = 20) -> list[dict]:
        if service_id is None:
            return []
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        container_id,
                        container_name,
                        image,
                        state,
                        status,
                        health_status,
                        restart_count,
                        captured_at
                    FROM container_snapshots
                    WHERE project_id = %s AND service_id = %s
                    ORDER BY captured_at DESC
                    LIMIT %s
                    """,
                    (project_id, service_id, limit),
                )
                return [dict(row) for row in cursor.fetchall()]

    def get_service_repo_mappings(self, *, project_id: str, service_id: str | None) -> list[dict]:
        if service_id is None:
            return []
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id, project_id, service_id, repo_id, repo_url, branch, path_prefix, metadata
                    FROM service_repo_mappings
                    WHERE project_id = %s AND service_id = %s
                    ORDER BY created_at DESC
                    """,
                    (project_id, service_id),
                )
                return [dict(row) for row in cursor.fetchall()]

    def get_service_repo_mapping(
        self,
        *,
        project_id: str,
        service_id: str,
    ) -> ServiceRepoMappingResponse | None:
        mappings = self.get_service_repo_mappings(project_id=project_id, service_id=service_id)
        if not mappings:
            return None
        return ServiceRepoMappingResponse(**mappings[0])

    def upsert_service_repo_mapping(
        self,
        *,
        project_id: str,
        service_id: str,
        repo_id: str,
        repo_url: str | None,
        branch: str | None,
        path_prefix: str | None,
    ) -> ServiceRepoMappingResponse:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT 1
                    FROM services
                    WHERE id = %s AND project_id = %s
                    """,
                    (service_id, project_id),
                )
                if cursor.fetchone() is None:
                    raise RemediationError("Service not found.", 404)

                cursor.execute(
                    """
                    SELECT url
                    FROM repos
                    WHERE id = %s
                    """,
                    (repo_id,),
                )
                repo = cursor.fetchone()
                if repo is None:
                    raise RemediationError("Indexed repository not found.", 404)

                resolved_repo_url = repo_url or repo["url"]
                cursor.execute(
                    """
                    DELETE FROM service_repo_mappings
                    WHERE project_id = %s AND service_id = %s
                    """,
                    (project_id, service_id),
                )
                cursor.execute(
                    """
                    INSERT INTO service_repo_mappings (
                        project_id,
                        service_id,
                        repo_id,
                        repo_url,
                        branch,
                        path_prefix
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING id, project_id, service_id, repo_id, repo_url, branch, path_prefix, created_at, updated_at
                    """,
                    (project_id, service_id, repo_id, resolved_repo_url, branch, path_prefix),
                )
                row = cursor.fetchone()
                self._insert_audit_log(
                    cursor,
                    project_id=project_id,
                    agent_id=None,
                    service_id=service_id,
                    action_id=None,
                    actor_type="user",
                    actor_id="dashboard",
                    event_type="service_repo_mapping_saved",
                    message=f"Mapped service {service_id} to repo {repo_id}.",
                    payload={
                        "repo_id": repo_id,
                        "repo_url": resolved_repo_url,
                        "branch": branch,
                        "path_prefix": path_prefix,
                    },
                )
        return ServiceRepoMappingResponse(**row)

    def get_auto_correction_policy(self, project_id: str) -> AutoCorrectionPolicyResponse:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT enabled, requires_approval, constraints
                    FROM remediation_policies
                    WHERE project_id = %s
                        AND action_type = 'restart_container'
                        AND name = 'restart_unhealthy_container'
                    ORDER BY updated_at DESC
                    LIMIT 1
                    """,
                    (project_id,),
                )
                row = cursor.fetchone()
        if not row:
            return _default_auto_correction_policy(project_id)

        constraints = row["constraints"] or {}
        return AutoCorrectionPolicyResponse(
            project_id=project_id,
            restart_unhealthy_container_enabled=bool(row["enabled"]),
            min_confidence=float(constraints.get("min_confidence", 0.8)),
            max_runs_per_hour=int(constraints.get("max_runs_per_hour", 1)),
            allowed_services=list(constraints.get("allowed_services", [])),
            require_human_approval=bool(row["requires_approval"]),
        )

    def upsert_auto_correction_policy(
        self,
        *,
        project_id: str,
        restart_unhealthy_container_enabled: bool,
        min_confidence: float,
        max_runs_per_hour: int,
        allowed_services: list[str],
        require_human_approval: bool,
    ) -> AutoCorrectionPolicyResponse:
        policy_id = f"{project_id}:restart_unhealthy_container"
        constraints = {
            "min_confidence": min_confidence,
            "max_runs_per_hour": min(max_runs_per_hour, 3),
            "allowed_services": allowed_services,
        }
        with connect(DATABASE_URL) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO remediation_policies (
                        id,
                        project_id,
                        name,
                        description,
                        action_type,
                        requires_approval,
                        enabled,
                        constraints
                    )
                    VALUES (%s, %s, 'restart_unhealthy_container', %s, 'restart_container', %s, %s, %s::jsonb)
                    ON CONFLICT (id) DO UPDATE SET
                        requires_approval = EXCLUDED.requires_approval,
                        enabled = EXCLUDED.enabled,
                        constraints = EXCLUDED.constraints,
                        updated_at = now()
                    """,
                    (
                        policy_id,
                        project_id,
                        "Automatically queue low-risk restarts for unhealthy Docker containers.",
                        require_human_approval,
                        restart_unhealthy_container_enabled,
                        _json_literal(constraints),
                    ),
                )
                self._insert_audit_log(
                    cursor,
                    project_id=project_id,
                    agent_id=None,
                    service_id=None,
                    action_id=None,
                    actor_type="user",
                    actor_id="dashboard",
                    event_type="auto_correction_policy_saved",
                    message="Auto-correction policy updated.",
                    payload={
                        "restart_unhealthy_container_enabled": restart_unhealthy_container_enabled,
                        "require_human_approval": require_human_approval,
                        **constraints,
                    },
                )
        return self.get_auto_correction_policy(project_id)

    def get_latest_remediation_target(self, *, project_id: str, service_id: str | None) -> dict | None:
        if service_id is None:
            return None
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT agent_id, service_id, container_id, container_name, status, state, captured_at
                    FROM container_snapshots
                    WHERE project_id = %s AND service_id = %s
                    ORDER BY captured_at DESC
                    LIMIT 1
                    """,
                    (project_id, service_id),
                )
                row = cursor.fetchone()
        return dict(row) if row else None

    def log_auto_correction_decision(
        self,
        *,
        project_id: str,
        service_id: str | None,
        agent_id: str | None,
        action_id: str | None,
        decision: str,
        reason: str,
        payload: dict,
    ) -> None:
        with connect(DATABASE_URL) as conn:
            with conn.cursor() as cursor:
                self._insert_audit_log(
                    cursor,
                    project_id=project_id,
                    agent_id=agent_id,
                    service_id=service_id,
                    action_id=action_id,
                    actor_type="system",
                    actor_id="auto-correction",
                    event_type=f"auto_correction_{decision}",
                    message=reason,
                    payload=payload,
                )

    def upsert_root_cause_report(
        self,
        *,
        project_id: str,
        incident_id: str,
        root_cause: str,
        confidence: float,
        evidence: list[dict],
        recommended_runtime_action: str,
        relevant_files: list[dict],
        suggested_code_fix_summary: str,
        model: str,
        status: str = "complete",
    ) -> str:
        report_id = str(uuid4())
        with connect(DATABASE_URL) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO root_cause_reports (
                        id,
                        project_id,
                        incident_id,
                        status,
                        root_cause,
                        confidence,
                        evidence,
                        related_files,
                        relevant_files,
                        recommended_runtime_action,
                        suggested_code_fix_summary,
                        model
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s, %s)
                    ON CONFLICT (incident_id) DO UPDATE SET
                        status = EXCLUDED.status,
                        root_cause = EXCLUDED.root_cause,
                        confidence = EXCLUDED.confidence,
                        evidence = EXCLUDED.evidence,
                        related_files = EXCLUDED.related_files,
                        relevant_files = EXCLUDED.relevant_files,
                        recommended_runtime_action = EXCLUDED.recommended_runtime_action,
                        suggested_code_fix_summary = EXCLUDED.suggested_code_fix_summary,
                        model = EXCLUDED.model,
                        updated_at = now()
                    RETURNING id
                    """,
                    (
                        report_id,
                        project_id,
                        incident_id,
                        status,
                        root_cause,
                        confidence,
                        _json_literal(evidence),
                        _json_literal(relevant_files),
                        _json_literal(relevant_files),
                        recommended_runtime_action,
                        suggested_code_fix_summary,
                        model,
                    ),
                )
                row = cursor.fetchone()
        return str(row[0])

    def project_exists(self, project_id: str) -> bool:
        with connect(DATABASE_URL) as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1 FROM projects WHERE id = %s", (project_id,))
                return cursor.fetchone() is not None

    def agent_belongs_to_project(self, agent_id: str, project_id: str) -> bool:
        with connect(DATABASE_URL) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT 1 FROM agents WHERE id = %s AND project_id = %s",
                    (agent_id, project_id),
                )
                return cursor.fetchone() is not None

    def register_agent(
        self,
        *,
        project_id: str,
        hostname: str,
        agent_version: str,
        environment: str,
        agent_key_hash: str,
    ) -> str:
        agent_id = str(uuid4())
        now = datetime.now(timezone.utc)
        with connect(DATABASE_URL) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO agents (
                        id,
                        project_id,
                        name,
                        agent_key_hash,
                        host_name,
                        version,
                        environment,
                        status,
                        last_seen_at,
                        last_heartbeat_at,
                        containers_seen
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 'healthy', %s, %s, 0)
                    """,
                    (
                        agent_id,
                        project_id,
                        hostname,
                        agent_key_hash,
                        hostname,
                        agent_version,
                        environment,
                        now,
                        now,
                    ),
                )
        return agent_id

    def update_agent_heartbeat(
        self,
        *,
        agent_id: str,
        status: AgentHeartbeatStatus,
        containers_seen: int,
        timestamp: datetime,
    ) -> AgentHeartbeatResponse | None:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE agents
                    SET
                        status = %s,
                        containers_seen = %s,
                        last_seen_at = %s,
                        last_heartbeat_at = %s,
                        updated_at = now()
                    WHERE id = %s
                    RETURNING id, status, containers_seen, last_seen_at
                    """,
                    (status, containers_seen, timestamp, timestamp, agent_id),
                )
                row = cursor.fetchone()

        if row is None:
            return None

        return AgentHeartbeatResponse(
            agent_id=row["id"],
            status=row["status"],
            containers_seen=row["containers_seen"],
            last_seen_at=row["last_seen_at"],
            connection_state=connection_state_for_last_seen(row["last_seen_at"]),
        )

    def ingest_container_snapshots(
        self,
        *,
        project_id: str,
        agent_id: str,
        containers: list[ContainerSnapshotIn],
    ) -> int:
        accepted = 0
        with connect(DATABASE_URL) as conn:
            with conn.cursor() as cursor:
                for container in containers:
                    service_id = self._upsert_service(
                        cursor,
                        project_id=project_id,
                        container_name=container.container_name,
                        image=container.image,
                    )
                    cursor.execute(
                        """
                        INSERT INTO container_snapshots (
                            project_id,
                            agent_id,
                            service_id,
                            container_id,
                            container_name,
                            image,
                            image_id,
                            state,
                            status,
                            health_status,
                            restart_count,
                            labels,
                            ports,
                            captured_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s)
                        """,
                        (
                            project_id,
                            agent_id,
                            service_id,
                            container.container_id,
                            container.container_name,
                            container.image,
                            container.image_id,
                            container.state,
                            container.status,
                            container.health_status,
                            container.restart_count,
                            _json_literal(container.labels),
                            _json_literal(container.ports),
                            container.captured_at,
                        ),
                    )
                    accepted += 1
        return accepted

    def ingest_runtime_logs(
        self,
        *,
        project_id: str,
        agent_id: str,
        batches: list[RuntimeLogBatchIn],
    ) -> tuple[int, int]:
        accepted = 0
        skipped = 0
        with connect(DATABASE_URL) as conn:
            with conn.cursor() as cursor:
                for batch in batches:
                    service_id = self._upsert_service(
                        cursor,
                        project_id=project_id,
                        container_name=batch.container_name,
                        image=None,
                    )
                    for line in batch.lines:
                        message_hash = _message_hash(batch.container_id, batch.captured_at, line)
                        cursor.execute(
                            """
                            INSERT INTO runtime_logs (
                                project_id,
                                agent_id,
                                service_id,
                                container_id,
                                message,
                                message_hash,
                                log_timestamp
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (project_id, agent_id, container_id, log_timestamp, message_hash)
                            DO NOTHING
                            """,
                            (
                                project_id,
                                agent_id,
                                service_id,
                                batch.container_id,
                                line,
                                message_hash,
                                batch.captured_at,
                            ),
                        )
                        if cursor.rowcount == 1:
                            accepted += 1
                        else:
                            skipped += 1
        return accepted, skipped

    def ingest_runtime_metrics(
        self,
        *,
        project_id: str,
        agent_id: str,
        metrics: list[RuntimeMetricIn],
    ) -> int:
        accepted = 0
        with connect(DATABASE_URL) as conn:
            with conn.cursor() as cursor:
                for metric in metrics:
                    service_id = self._upsert_service(
                        cursor,
                        project_id=project_id,
                        container_name=metric.container_name,
                        image=None,
                    )
                    cursor.execute(
                        """
                        INSERT INTO runtime_metrics (
                            project_id,
                            agent_id,
                            service_id,
                            container_id,
                            cpu_percent,
                            memory_usage_bytes,
                            memory_limit_bytes,
                            network_rx_bytes,
                            network_tx_bytes,
                            block_read_bytes,
                            block_write_bytes,
                            pids,
                            metric_timestamp
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            project_id,
                            agent_id,
                            service_id,
                            metric.container_id,
                            metric.cpu_percent,
                            metric.memory_usage_bytes,
                            metric.memory_limit_bytes,
                            metric.network_rx_bytes,
                            metric.network_tx_bytes,
                            metric.block_read_bytes,
                            metric.block_write_bytes,
                            metric.pids,
                            metric.metric_timestamp,
                        ),
                    )
                    accepted += 1
        return accepted

    def create_remediation_action(
        self,
        *,
        project_id: str,
        agent_id: str,
        service_id: str,
        container_id: str,
        action_type: str,
        requested_by: str | None,
    ) -> RemediationActionResponse:
        if action_type != "restart_container":
            raise RemediationError("Unsupported remediation action.", 400)

        action_id = str(uuid4())
        payload = {
            "container_id": container_id,
            "action_type": action_type,
        }
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                if not self._container_seen_by_agent(
                    cursor,
                    project_id=project_id,
                    agent_id=agent_id,
                    service_id=service_id,
                    container_id=container_id,
                ):
                    raise RemediationError("Container was not discovered by this agent for this project.", 404)

                cursor.execute(
                    """
                    SELECT count(*) AS restart_count
                    FROM remediation_actions
                    WHERE project_id = %s
                        AND agent_id = %s
                        AND service_id = %s
                        AND action_type = 'restart_container'
                        AND payload->>'container_id' = %s
                        AND status IN ('pending', 'running', 'succeeded')
                        AND created_at >= now() - interval '1 hour'
                    """,
                    (project_id, agent_id, service_id, container_id),
                )
                restart_count = int(cursor.fetchone()["restart_count"])
                if restart_count >= 3:
                    raise RemediationError("Restart limit reached for this container. Try again after one hour.", 429)

                cursor.execute(
                    """
                    INSERT INTO remediation_actions (
                        id,
                        project_id,
                        agent_id,
                        service_id,
                        action_type,
                        status,
                        requested_by,
                        approved_by,
                        approved_at,
                        payload
                    )
                    VALUES (%s, %s, %s, %s, %s, 'pending', %s, %s, now(), %s::jsonb)
                    RETURNING id, project_id, agent_id, service_id, action_type, status, payload, created_at, updated_at
                    """,
                    (
                        action_id,
                        project_id,
                        agent_id,
                        service_id,
                        action_type,
                        requested_by,
                        requested_by,
                        _json_literal(payload),
                    ),
                )
                action = cursor.fetchone()
                self._insert_audit_log(
                    cursor,
                    project_id=project_id,
                    agent_id=agent_id,
                    service_id=service_id,
                    action_id=action_id,
                    actor_type="user",
                    actor_id=requested_by,
                    event_type="remediation_action_created",
                    message=f"Queued {action_type} for container {container_id}.",
                    payload=payload,
                )

        return RemediationActionResponse(**action)

    def claim_agent_actions(self, *, agent_id: str, limit: int = 10) -> list[AgentActionResponse]:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    WITH selected AS (
                        SELECT id
                        FROM remediation_actions
                        WHERE agent_id = %s
                            AND status = 'pending'
                        ORDER BY created_at ASC
                        LIMIT %s
                        FOR UPDATE SKIP LOCKED
                    )
                    UPDATE remediation_actions
                    SET status = 'running', updated_at = now()
                    FROM selected
                    WHERE remediation_actions.id = selected.id
                    RETURNING
                        remediation_actions.id,
                        remediation_actions.project_id,
                        remediation_actions.agent_id,
                        remediation_actions.service_id,
                        remediation_actions.action_type,
                        remediation_actions.status,
                        remediation_actions.payload
                    """,
                    (agent_id, limit),
                )
                rows = cursor.fetchall()
                for row in rows:
                    self._insert_audit_log(
                        cursor,
                        project_id=row["project_id"],
                        agent_id=row["agent_id"],
                        service_id=row["service_id"],
                        action_id=row["id"],
                        actor_type="agent",
                        actor_id=agent_id,
                        event_type="remediation_action_claimed",
                        message=f"Agent claimed {row['action_type']}.",
                        payload=row["payload"],
                    )
        return [AgentActionResponse(**row) for row in rows]

    def record_remediation_result(
        self,
        *,
        action_id: str,
        agent_id: str,
        status: str,
        result: str | None,
        error: str | None,
    ) -> RemediationActionResponse | None:
        with connect(DATABASE_URL, row_factory=dict_row) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE remediation_actions
                    SET
                        status = %s,
                        result = %s,
                        error = %s,
                        executed_at = now(),
                        updated_at = now()
                    WHERE id = %s
                        AND agent_id = %s
                        AND status IN ('pending', 'running')
                    RETURNING id, project_id, agent_id, service_id, action_type, status, payload, created_at, updated_at
                    """,
                    (status, result, error, action_id, agent_id),
                )
                action = cursor.fetchone()
                if action is None:
                    return None
                self._insert_audit_log(
                    cursor,
                    project_id=action["project_id"],
                    agent_id=action["agent_id"],
                    service_id=action["service_id"],
                    action_id=action["id"],
                    actor_type="agent",
                    actor_id=agent_id,
                    event_type=f"remediation_action_{status}",
                    message=result if status == "succeeded" else error,
                    payload={"result": result, "error": error, "status": status},
                )
        return RemediationActionResponse(**action)

    def _ensure_schema(self) -> None:
        with connect(DATABASE_URL) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS projects (
                        id text PRIMARY KEY,
                        name text NOT NULL,
                        description text,
                        external_ref text,
                        metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
                        created_at timestamptz NOT NULL DEFAULT now(),
                        updated_at timestamptz NOT NULL DEFAULT now()
                    )
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS agents (
                        id text PRIMARY KEY,
                        project_id text NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                        name text NOT NULL,
                        agent_key_hash text NOT NULL,
                        host_name text,
                        docker_version text,
                        version text,
                        environment text NOT NULL DEFAULT 'docker',
                        status text NOT NULL DEFAULT 'active',
                        containers_seen integer NOT NULL DEFAULT 0,
                        last_seen_at timestamptz,
                        last_heartbeat_at timestamptz,
                        metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
                        created_at timestamptz NOT NULL DEFAULT now(),
                        updated_at timestamptz NOT NULL DEFAULT now()
                    )
                    """
                )
                cursor.execute("ALTER TABLE agents ADD COLUMN IF NOT EXISTS environment text NOT NULL DEFAULT 'docker'")
                cursor.execute("ALTER TABLE agents ADD COLUMN IF NOT EXISTS containers_seen integer NOT NULL DEFAULT 0")
                cursor.execute("ALTER TABLE agents ADD COLUMN IF NOT EXISTS last_seen_at timestamptz")
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS services (
                        id text PRIMARY KEY,
                        project_id text NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                        name text NOT NULL,
                        environment text NOT NULL DEFAULT 'default',
                        runtime_kind text NOT NULL DEFAULT 'docker',
                        image text,
                        container_name text,
                        metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
                        created_at timestamptz NOT NULL DEFAULT now(),
                        updated_at timestamptz NOT NULL DEFAULT now(),
                        UNIQUE (project_id, name, environment)
                    )
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS service_repo_mappings (
                        id bigserial PRIMARY KEY,
                        project_id text NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                        service_id text NOT NULL REFERENCES services(id) ON DELETE CASCADE,
                        repo_id text NOT NULL,
                        repo_url text,
                        branch text,
                        path_prefix text,
                        metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
                        created_at timestamptz NOT NULL DEFAULT now(),
                        updated_at timestamptz NOT NULL DEFAULT now(),
                        UNIQUE (service_id, repo_id, branch, path_prefix)
                    )
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS container_snapshots (
                        id bigserial PRIMARY KEY,
                        project_id text NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                        agent_id text NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
                        service_id text REFERENCES services(id) ON DELETE SET NULL,
                        container_id text NOT NULL,
                        container_name text,
                        image text,
                        image_id text,
                        state text,
                        status text,
                        health_status text,
                        restart_count integer NOT NULL DEFAULT 0,
                        labels jsonb NOT NULL DEFAULT '{}'::jsonb,
                        ports jsonb NOT NULL DEFAULT '[]'::jsonb,
                        captured_at timestamptz NOT NULL DEFAULT now(),
                        created_at timestamptz NOT NULL DEFAULT now()
                    )
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS runtime_logs (
                        id bigserial PRIMARY KEY,
                        project_id text NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                        agent_id text NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
                        service_id text REFERENCES services(id) ON DELETE SET NULL,
                        container_id text NOT NULL,
                        stream text,
                        level text,
                        message text NOT NULL,
                        message_hash text,
                        redacted boolean NOT NULL DEFAULT false,
                        log_timestamp timestamptz NOT NULL,
                        created_at timestamptz NOT NULL DEFAULT now()
                    )
                    """
                )
                cursor.execute("ALTER TABLE runtime_logs ADD COLUMN IF NOT EXISTS message_hash text")
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS runtime_metrics (
                        id bigserial PRIMARY KEY,
                        project_id text NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                        agent_id text NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
                        service_id text REFERENCES services(id) ON DELETE SET NULL,
                        container_id text NOT NULL,
                        cpu_percent double precision,
                        memory_usage_bytes bigint,
                        memory_limit_bytes bigint,
                        network_rx_bytes bigint,
                        network_tx_bytes bigint,
                        block_read_bytes bigint,
                        block_write_bytes bigint,
                        pids integer,
                        metric_timestamp timestamptz NOT NULL,
                        created_at timestamptz NOT NULL DEFAULT now()
                    )
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS incidents (
                        id text PRIMARY KEY,
                        project_id text NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                        service_id text REFERENCES services(id) ON DELETE SET NULL,
                        agent_id text REFERENCES agents(id) ON DELETE SET NULL,
                        severity text NOT NULL,
                        status text NOT NULL DEFAULT 'open',
                        title text NOT NULL,
                        summary text,
                        detection_rule text,
                        symptoms jsonb NOT NULL DEFAULT '{}'::jsonb,
                        first_seen_at timestamptz NOT NULL DEFAULT now(),
                        last_seen_at timestamptz NOT NULL DEFAULT now(),
                        resolved_at timestamptz,
                        metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
                        created_at timestamptz NOT NULL DEFAULT now(),
                        updated_at timestamptz NOT NULL DEFAULT now()
                    )
                    """
                )
                cursor.execute("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS symptoms jsonb NOT NULL DEFAULT '{}'::jsonb")
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS root_cause_reports (
                        id text PRIMARY KEY,
                        project_id text NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                        incident_id text NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
                        status text NOT NULL DEFAULT 'draft',
                        hypothesis text,
                        root_cause text,
                        impact text,
                        evidence jsonb NOT NULL DEFAULT '[]'::jsonb,
                        related_files jsonb NOT NULL DEFAULT '[]'::jsonb,
                        relevant_files jsonb NOT NULL DEFAULT '[]'::jsonb,
                        confidence double precision,
                        recommended_runtime_action text,
                        suggested_code_fix_summary text,
                        model text,
                        created_at timestamptz NOT NULL DEFAULT now(),
                        updated_at timestamptz NOT NULL DEFAULT now()
                    )
                    """
                )
                cursor.execute("ALTER TABLE root_cause_reports ADD COLUMN IF NOT EXISTS relevant_files jsonb NOT NULL DEFAULT '[]'::jsonb")
                cursor.execute("ALTER TABLE root_cause_reports ADD COLUMN IF NOT EXISTS recommended_runtime_action text")
                cursor.execute("ALTER TABLE root_cause_reports ADD COLUMN IF NOT EXISTS suggested_code_fix_summary text")
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS remediation_policies (
                        id text PRIMARY KEY,
                        project_id text NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                        name text NOT NULL,
                        description text,
                        action_type text NOT NULL,
                        requires_approval boolean NOT NULL DEFAULT true,
                        enabled boolean NOT NULL DEFAULT true,
                        constraints jsonb NOT NULL DEFAULT '{}'::jsonb,
                        created_at timestamptz NOT NULL DEFAULT now(),
                        updated_at timestamptz NOT NULL DEFAULT now()
                    )
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS remediation_actions (
                        id text PRIMARY KEY,
                        project_id text NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                        incident_id text REFERENCES incidents(id) ON DELETE SET NULL,
                        policy_id text REFERENCES remediation_policies(id) ON DELETE SET NULL,
                        agent_id text REFERENCES agents(id) ON DELETE SET NULL,
                        service_id text REFERENCES services(id) ON DELETE SET NULL,
                        action_type text NOT NULL,
                        status text NOT NULL DEFAULT 'proposed',
                        requested_by text,
                        approved_by text,
                        approved_at timestamptz,
                        executed_at timestamptz,
                        result text,
                        error text,
                        payload jsonb NOT NULL DEFAULT '{}'::jsonb,
                        created_at timestamptz NOT NULL DEFAULT now(),
                        updated_at timestamptz NOT NULL DEFAULT now()
                    )
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS audit_logs (
                        id bigserial PRIMARY KEY,
                        project_id text REFERENCES projects(id) ON DELETE SET NULL,
                        agent_id text REFERENCES agents(id) ON DELETE SET NULL,
                        service_id text REFERENCES services(id) ON DELETE SET NULL,
                        incident_id text REFERENCES incidents(id) ON DELETE SET NULL,
                        action_id text REFERENCES remediation_actions(id) ON DELETE SET NULL,
                        actor_type text NOT NULL,
                        actor_id text,
                        event_type text NOT NULL,
                        message text,
                        payload jsonb NOT NULL DEFAULT '{}'::jsonb,
                        created_at timestamptz NOT NULL DEFAULT now()
                    )
                    """
                )
                self._ensure_indexes(cursor)

    def _ensure_indexes(self, cursor) -> None:
        indexes = (
            "CREATE INDEX IF NOT EXISTS projects_created_at_idx ON projects (created_at)",
            "CREATE INDEX IF NOT EXISTS projects_updated_at_idx ON projects (updated_at)",
            "CREATE INDEX IF NOT EXISTS agents_project_id_idx ON agents (project_id)",
            "CREATE INDEX IF NOT EXISTS agents_updated_at_idx ON agents (updated_at)",
            "CREATE INDEX IF NOT EXISTS agents_last_seen_at_idx ON agents (last_seen_at)",
            "CREATE INDEX IF NOT EXISTS agents_last_heartbeat_at_idx ON agents (last_heartbeat_at)",
            "CREATE INDEX IF NOT EXISTS services_project_id_idx ON services (project_id)",
            "CREATE INDEX IF NOT EXISTS services_updated_at_idx ON services (updated_at)",
            "CREATE INDEX IF NOT EXISTS service_repo_mappings_project_id_idx ON service_repo_mappings (project_id)",
            "CREATE INDEX IF NOT EXISTS service_repo_mappings_service_id_idx ON service_repo_mappings (service_id)",
            "CREATE INDEX IF NOT EXISTS service_repo_mappings_repo_id_idx ON service_repo_mappings (repo_id)",
            "CREATE INDEX IF NOT EXISTS service_repo_mappings_created_at_idx ON service_repo_mappings (created_at)",
            "CREATE INDEX IF NOT EXISTS service_repo_mappings_updated_at_idx ON service_repo_mappings (updated_at)",
            "CREATE INDEX IF NOT EXISTS container_snapshots_project_id_idx ON container_snapshots (project_id)",
            "CREATE INDEX IF NOT EXISTS container_snapshots_agent_id_idx ON container_snapshots (agent_id)",
            "CREATE INDEX IF NOT EXISTS container_snapshots_service_id_idx ON container_snapshots (service_id)",
            "CREATE INDEX IF NOT EXISTS container_snapshots_captured_at_idx ON container_snapshots (captured_at)",
            "CREATE INDEX IF NOT EXISTS container_snapshots_created_at_idx ON container_snapshots (created_at)",
            "CREATE INDEX IF NOT EXISTS runtime_logs_project_id_idx ON runtime_logs (project_id)",
            "CREATE INDEX IF NOT EXISTS runtime_logs_agent_id_idx ON runtime_logs (agent_id)",
            "CREATE INDEX IF NOT EXISTS runtime_logs_service_id_idx ON runtime_logs (service_id)",
            "CREATE INDEX IF NOT EXISTS runtime_logs_log_timestamp_idx ON runtime_logs (log_timestamp)",
            "CREATE INDEX IF NOT EXISTS runtime_logs_created_at_idx ON runtime_logs (created_at)",
            "CREATE INDEX IF NOT EXISTS runtime_metrics_project_id_idx ON runtime_metrics (project_id)",
            "CREATE INDEX IF NOT EXISTS runtime_metrics_agent_id_idx ON runtime_metrics (agent_id)",
            "CREATE INDEX IF NOT EXISTS runtime_metrics_service_id_idx ON runtime_metrics (service_id)",
            "CREATE INDEX IF NOT EXISTS runtime_metrics_metric_timestamp_idx ON runtime_metrics (metric_timestamp)",
            "CREATE INDEX IF NOT EXISTS runtime_metrics_created_at_idx ON runtime_metrics (created_at)",
            "CREATE INDEX IF NOT EXISTS incidents_project_id_idx ON incidents (project_id)",
            "CREATE INDEX IF NOT EXISTS incidents_agent_id_idx ON incidents (agent_id)",
            "CREATE INDEX IF NOT EXISTS incidents_service_id_idx ON incidents (service_id)",
            "CREATE INDEX IF NOT EXISTS incidents_detection_rule_idx ON incidents (detection_rule)",
            "CREATE INDEX IF NOT EXISTS incidents_created_at_idx ON incidents (created_at)",
            "CREATE INDEX IF NOT EXISTS incidents_last_seen_at_idx ON incidents (last_seen_at)",
            "CREATE INDEX IF NOT EXISTS root_cause_reports_project_id_idx ON root_cause_reports (project_id)",
            "CREATE INDEX IF NOT EXISTS root_cause_reports_incident_id_idx ON root_cause_reports (incident_id)",
            "CREATE INDEX IF NOT EXISTS root_cause_reports_created_at_idx ON root_cause_reports (created_at)",
            "CREATE INDEX IF NOT EXISTS root_cause_reports_updated_at_idx ON root_cause_reports (updated_at)",
            "CREATE INDEX IF NOT EXISTS remediation_policies_project_id_idx ON remediation_policies (project_id)",
            "CREATE INDEX IF NOT EXISTS remediation_policies_created_at_idx ON remediation_policies (created_at)",
            "CREATE INDEX IF NOT EXISTS remediation_policies_updated_at_idx ON remediation_policies (updated_at)",
            "CREATE INDEX IF NOT EXISTS remediation_actions_project_id_idx ON remediation_actions (project_id)",
            "CREATE INDEX IF NOT EXISTS remediation_actions_agent_id_idx ON remediation_actions (agent_id)",
            "CREATE INDEX IF NOT EXISTS remediation_actions_service_id_idx ON remediation_actions (service_id)",
            "CREATE INDEX IF NOT EXISTS remediation_actions_incident_id_idx ON remediation_actions (incident_id)",
            "CREATE INDEX IF NOT EXISTS remediation_actions_created_at_idx ON remediation_actions (created_at)",
            "CREATE INDEX IF NOT EXISTS remediation_actions_updated_at_idx ON remediation_actions (updated_at)",
            "CREATE INDEX IF NOT EXISTS audit_logs_project_id_idx ON audit_logs (project_id)",
            "CREATE INDEX IF NOT EXISTS audit_logs_agent_id_idx ON audit_logs (agent_id)",
            "CREATE INDEX IF NOT EXISTS audit_logs_service_id_idx ON audit_logs (service_id)",
            "CREATE INDEX IF NOT EXISTS audit_logs_incident_id_idx ON audit_logs (incident_id)",
            "CREATE INDEX IF NOT EXISTS audit_logs_action_id_idx ON audit_logs (action_id)",
            "CREATE INDEX IF NOT EXISTS audit_logs_created_at_idx ON audit_logs (created_at)",
        )
        for index in indexes:
            cursor.execute(index)
        cursor.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS root_cause_reports_incident_id_unique_idx
            ON root_cause_reports (incident_id)
            """
        )
        cursor.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS runtime_logs_dedupe_idx
            ON runtime_logs (project_id, agent_id, container_id, log_timestamp, message_hash)
            WHERE message_hash IS NOT NULL
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS remediation_actions_restart_guard_idx
            ON remediation_actions (project_id, agent_id, service_id, action_type, created_at)
            """
        )

    def _upsert_service(self, cursor, *, project_id: str, container_name: str, image: str | None) -> str:
        service_id = _service_id(project_id, container_name)
        cursor.execute(
            """
            INSERT INTO services (id, project_id, name, environment, runtime_kind, image, container_name)
            VALUES (%s, %s, %s, 'docker', 'docker', %s, %s)
            ON CONFLICT (project_id, name, environment) DO UPDATE SET
                image = COALESCE(EXCLUDED.image, services.image),
                container_name = EXCLUDED.container_name,
                updated_at = now()
            RETURNING id
            """,
            (service_id, project_id, container_name, image, container_name),
        )
        return str(cursor.fetchone()[0])

    def _container_seen_by_agent(
        self,
        cursor,
        *,
        project_id: str,
        agent_id: str,
        service_id: str,
        container_id: str,
    ) -> bool:
        cursor.execute(
            """
            SELECT 1
            FROM container_snapshots
            WHERE project_id = %s
                AND agent_id = %s
                AND service_id = %s
                AND container_id = %s
            ORDER BY captured_at DESC
            LIMIT 1
            """,
            (project_id, agent_id, service_id, container_id),
        )
        return cursor.fetchone() is not None

    def _insert_audit_log(
        self,
        cursor,
        *,
        project_id: str | None,
        agent_id: str | None,
        service_id: str | None,
        action_id: str | None,
        actor_type: str,
        actor_id: str | None,
        event_type: str,
        message: str | None,
        payload: dict,
    ) -> None:
        cursor.execute(
            """
            INSERT INTO audit_logs (
                project_id,
                agent_id,
                service_id,
                action_id,
                actor_type,
                actor_id,
                event_type,
                message,
                payload
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
            """,
            (
                project_id,
                agent_id,
                service_id,
                action_id,
                actor_type,
                actor_id,
                event_type,
                message,
                _json_literal(payload),
            ),
        )


def connection_state_for_last_seen(last_seen_at: datetime | None) -> str:
    if last_seen_at is None:
        return "disconnected"
    age_seconds = (datetime.now(timezone.utc) - last_seen_at).total_seconds()
    if age_seconds <= 90:
        return "connected"
    if age_seconds <= 300:
        return "warning"
    return "disconnected"


def _default_auto_correction_policy(project_id: str) -> AutoCorrectionPolicyResponse:
    return AutoCorrectionPolicyResponse(
        project_id=project_id,
        restart_unhealthy_container_enabled=False,
        min_confidence=0.8,
        max_runs_per_hour=1,
        allowed_services=[],
        require_human_approval=True,
    )


def _service_id(project_id: str, container_name: str) -> str:
    digest = hashlib.sha1(f"{project_id}:{container_name}".encode("utf-8")).hexdigest()[:16]
    return f"svc-{digest}"


def _message_hash(container_id: str, timestamp: datetime, message: str) -> str:
    value = f"{container_id}:{timestamp.isoformat()}:{message}"
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _json_literal(value: object) -> str:
    import json

    return json.dumps(value)
