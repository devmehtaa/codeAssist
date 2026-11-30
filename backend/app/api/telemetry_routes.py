from fastapi import APIRouter, Header, HTTPException, status

from app.api.agent_routes import _validate_agent_api_key
from app.db.runtime_store import RuntimeStore
from app.models.schemas import (
    ContainerSnapshotsRequest,
    RuntimeLogsRequest,
    RuntimeMetricsRequest,
    TelemetryIngestResponse,
)
from app.services.incident_detector import RuntimeIncidentDetector


router = APIRouter(prefix="/api/telemetry", tags=["telemetry"])

MAX_LOG_LINES_PER_REQUEST = 10_000


@router.post("/containers", response_model=TelemetryIngestResponse)
def ingest_container_snapshots(
    payload: ContainerSnapshotsRequest,
    x_agent_api_key: str = Header(default=""),
) -> TelemetryIngestResponse:
    _validate_agent_api_key(x_agent_api_key)
    store = _validated_store(payload.project_id, payload.agent_id)
    accepted = store.ingest_container_snapshots(
        project_id=payload.project_id,
        agent_id=payload.agent_id,
        containers=payload.containers,
    )
    _run_detection(store, payload.project_id, payload.agent_id)
    return TelemetryIngestResponse(accepted=accepted)


@router.post("/logs", response_model=TelemetryIngestResponse)
def ingest_runtime_logs(
    payload: RuntimeLogsRequest,
    x_agent_api_key: str = Header(default=""),
) -> TelemetryIngestResponse:
    _validate_agent_api_key(x_agent_api_key)
    line_count = sum(len(batch.lines) for batch in payload.batches)
    if line_count > MAX_LOG_LINES_PER_REQUEST:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Too many log lines. Maximum is {MAX_LOG_LINES_PER_REQUEST}.",
        )

    store = _validated_store(payload.project_id, payload.agent_id)
    accepted, skipped = store.ingest_runtime_logs(
        project_id=payload.project_id,
        agent_id=payload.agent_id,
        batches=payload.batches,
    )
    _run_detection(store, payload.project_id, payload.agent_id)
    return TelemetryIngestResponse(accepted=accepted, skipped=skipped)


@router.post("/metrics", response_model=TelemetryIngestResponse)
def ingest_runtime_metrics(
    payload: RuntimeMetricsRequest,
    x_agent_api_key: str = Header(default=""),
) -> TelemetryIngestResponse:
    _validate_agent_api_key(x_agent_api_key)
    store = _validated_store(payload.project_id, payload.agent_id)
    accepted = store.ingest_runtime_metrics(
        project_id=payload.project_id,
        agent_id=payload.agent_id,
        metrics=payload.metrics,
    )
    _run_detection(store, payload.project_id, payload.agent_id)
    return TelemetryIngestResponse(accepted=accepted)


def _validated_store(project_id: str, agent_id: str) -> RuntimeStore:
    store = RuntimeStore()
    if not store.project_exists(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    if not store.agent_belongs_to_project(agent_id, project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found for project.")
    return store


def _run_detection(store: RuntimeStore, project_id: str, agent_id: str) -> None:
    try:
        RuntimeIncidentDetector(store=store).detect(project_id=project_id, agent_id=agent_id)
    except Exception as exc:
        print(f"Runtime incident detection failed: {exc}", flush=True)
