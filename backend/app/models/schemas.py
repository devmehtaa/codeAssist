from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, HttpUrl


AiProvider = Literal["openai", "llama"]
IndexJobStatus = Literal["queued", "running", "indexed", "failed"]
AgentHeartbeatStatus = Literal["healthy", "warning", "unhealthy", "disconnected"]
RemediationActionType = Literal["restart_container"]
RemediationActionStatus = Literal["pending", "running", "succeeded", "failed"]


class RepoIndexRequest(BaseModel):
    repo_url: HttpUrl
    ai_provider: AiProvider = "openai"


class RepoIndexResponse(BaseModel):
    job_id: str
    repo_id: str
    repo_url: str
    ai_provider: AiProvider
    files_indexed: int
    chunks_indexed: int
    status: str


class IndexedRepoResponse(BaseModel):
    id: str
    url: str
    created_at: datetime
    updated_at: datetime
    file_count: int = 0
    chunk_count: int = 0


class IndexJobResponse(BaseModel):
    job_id: str
    repo_id: str
    repo_url: str
    ai_provider: AiProvider
    status: IndexJobStatus
    progress: int
    files_indexed: int
    chunks_indexed: int
    failed_files: int
    error: str | None = None


class ChatRequest(BaseModel):
    repo_id: str
    question: str
    ai_provider: AiProvider = "openai"
    top_k: int = 6


class SourceChunk(BaseModel):
    file_path: str
    language: str
    start_line: int
    end_line: int
    content: str
    score: float | None = None


class ChatResponse(BaseModel):
    answer: str
    sources: list[SourceChunk]


class AgentRegisterRequest(BaseModel):
    project_id: str
    hostname: str
    agent_version: str
    environment: str = "docker"


class AgentRegisterResponse(BaseModel):
    agent_id: str
    status: str


class AgentHeartbeatRequest(BaseModel):
    agent_id: str
    status: AgentHeartbeatStatus
    containers_seen: int
    timestamp: datetime


class AgentHeartbeatResponse(BaseModel):
    agent_id: str
    status: AgentHeartbeatStatus
    containers_seen: int
    last_seen_at: datetime
    connection_state: Literal["connected", "warning", "disconnected"]


class ContainerSnapshotIn(BaseModel):
    container_id: str
    container_name: str
    image: str | None = None
    image_id: str | None = None
    state: str | None = None
    status: str | None = None
    health_status: str | None = None
    restart_count: int = 0
    labels: dict[str, Any] = Field(default_factory=dict)
    ports: dict[str, Any] = Field(default_factory=dict)
    captured_at: datetime


class ContainerSnapshotsRequest(BaseModel):
    project_id: str
    agent_id: str
    timestamp: datetime
    containers: list[ContainerSnapshotIn] = Field(default_factory=list, max_length=250)


class RuntimeLogBatchIn(BaseModel):
    container_id: str
    container_name: str
    lines: list[str] = Field(default_factory=list, max_length=250)
    captured_at: datetime


class RuntimeLogsRequest(BaseModel):
    project_id: str
    agent_id: str
    timestamp: datetime
    batches: list[RuntimeLogBatchIn] = Field(default_factory=list, max_length=100)


class RuntimeMetricIn(BaseModel):
    container_id: str
    container_name: str
    cpu_percent: float | None = None
    memory_usage_bytes: int | None = None
    memory_limit_bytes: int | None = None
    network_rx_bytes: int | None = None
    network_tx_bytes: int | None = None
    block_read_bytes: int | None = None
    block_write_bytes: int | None = None
    pids: int | None = None
    metric_timestamp: datetime


class RuntimeMetricsRequest(BaseModel):
    project_id: str
    agent_id: str
    timestamp: datetime
    metrics: list[RuntimeMetricIn] = Field(default_factory=list, max_length=250)


class TelemetryIngestResponse(BaseModel):
    accepted: int
    skipped: int = 0


class RuntimeProjectResponse(BaseModel):
    id: str
    name: str
    description: str | None = None
    created_at: datetime
    updated_at: datetime


class RuntimeAgentResponse(BaseModel):
    id: str
    project_id: str
    name: str
    host_name: str | None = None
    version: str | None = None
    environment: str
    status: str
    containers_seen: int
    last_seen_at: datetime | None = None
    connection_state: Literal["connected", "warning", "disconnected"]


class RuntimeServiceResponse(BaseModel):
    id: str
    project_id: str
    name: str
    environment: str
    image: str | None = None
    container_name: str | None = None
    latest_status: str | None = None
    latest_health_status: str | None = None
    latest_restart_count: int | None = None
    latest_cpu_percent: float | None = None
    latest_memory_usage_bytes: int | None = None
    latest_memory_limit_bytes: int | None = None
    latest_agent_id: str | None = None
    latest_container_id: str | None = None
    last_seen_at: datetime | None = None


class RuntimeLogResponse(BaseModel):
    id: int
    message: str
    level: str | None = None
    log_timestamp: datetime


class RuntimeServiceDetailResponse(BaseModel):
    service: RuntimeServiceResponse
    recent_logs: list[RuntimeLogResponse]
    repo_mapping: "ServiceRepoMappingResponse | None" = None


class RuntimeIncidentResponse(BaseModel):
    id: str
    project_id: str
    service_id: str | None = None
    severity: str
    status: str
    title: str
    summary: str | None = None
    recommended_runtime_action: str | None = None
    root_cause_confidence: float | None = None
    latest_agent_id: str | None = None
    latest_container_id: str | None = None
    created_at: datetime
    updated_at: datetime


class ServiceRepoMappingRequest(BaseModel):
    repo_id: str
    repo_url: str | None = None
    branch: str | None = None
    path_prefix: str | None = None


class ServiceRepoMappingResponse(BaseModel):
    id: int
    project_id: str
    service_id: str
    repo_id: str
    repo_url: str | None = None
    branch: str | None = None
    path_prefix: str | None = None
    created_at: datetime
    updated_at: datetime


class RemediationActionCreateRequest(BaseModel):
    project_id: str
    agent_id: str
    service_id: str
    container_id: str
    action_type: RemediationActionType = "restart_container"
    requested_by: str | None = "dashboard"


class RemediationActionResponse(BaseModel):
    id: str
    project_id: str
    agent_id: str | None = None
    service_id: str | None = None
    action_type: RemediationActionType
    status: RemediationActionStatus
    payload: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class AgentActionResponse(BaseModel):
    id: str
    project_id: str
    agent_id: str | None = None
    service_id: str | None = None
    action_type: RemediationActionType
    status: RemediationActionStatus
    payload: dict[str, Any]


class RemediationActionResultRequest(BaseModel):
    agent_id: str
    status: Literal["succeeded", "failed"]
    result: str | None = None
    error: str | None = None


class AutoCorrectionPolicyResponse(BaseModel):
    project_id: str
    restart_unhealthy_container_enabled: bool = False
    min_confidence: float = 0.8
    max_runs_per_hour: int = 1
    allowed_services: list[str] = Field(default_factory=list)
    require_human_approval: bool = True


class AutoCorrectionPolicyUpdateRequest(BaseModel):
    restart_unhealthy_container_enabled: bool = False
    min_confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    max_runs_per_hour: int = Field(default=1, ge=0, le=3)
    allowed_services: list[str] = Field(default_factory=list)
    require_human_approval: bool = True
