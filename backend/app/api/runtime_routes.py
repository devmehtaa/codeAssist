from fastapi import APIRouter, HTTPException, status

from app.db.runtime_store import RemediationError, RuntimeStore
from app.models.schemas import (
    AutoCorrectionPolicyResponse,
    AutoCorrectionPolicyUpdateRequest,
    RuntimeAgentResponse,
    RuntimeIncidentResponse,
    RuntimeProjectResponse,
    RuntimeServiceDetailResponse,
    RuntimeServiceResponse,
    ServiceRepoMappingRequest,
    ServiceRepoMappingResponse,
)


router = APIRouter(prefix="/api/runtime", tags=["runtime"])


@router.get("/projects", response_model=list[RuntimeProjectResponse])
def list_projects() -> list[RuntimeProjectResponse]:
    return RuntimeStore().list_projects()


@router.get("/projects/{project_id}/agents", response_model=list[RuntimeAgentResponse])
def list_project_agents(project_id: str) -> list[RuntimeAgentResponse]:
    _ensure_project_exists(project_id)
    return RuntimeStore().list_project_agents(project_id)


@router.get("/projects/{project_id}/services", response_model=list[RuntimeServiceResponse])
def list_project_services(project_id: str) -> list[RuntimeServiceResponse]:
    _ensure_project_exists(project_id)
    return RuntimeStore().list_project_services(project_id)


@router.get("/projects/{project_id}/services/{service_id}", response_model=RuntimeServiceDetailResponse)
def get_service_detail(project_id: str, service_id: str) -> RuntimeServiceDetailResponse:
    _ensure_project_exists(project_id)
    detail = RuntimeStore().get_service_detail(project_id=project_id, service_id=service_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found.")
    return detail


@router.get(
    "/projects/{project_id}/services/{service_id}/repo-mapping",
    response_model=ServiceRepoMappingResponse | None,
)
def get_service_repo_mapping(project_id: str, service_id: str) -> ServiceRepoMappingResponse | None:
    _ensure_project_exists(project_id)
    return RuntimeStore().get_service_repo_mapping(project_id=project_id, service_id=service_id)


@router.put(
    "/projects/{project_id}/services/{service_id}/repo-mapping",
    response_model=ServiceRepoMappingResponse,
)
def save_service_repo_mapping(
    project_id: str,
    service_id: str,
    payload: ServiceRepoMappingRequest,
) -> ServiceRepoMappingResponse:
    _ensure_project_exists(project_id)
    try:
        return RuntimeStore().upsert_service_repo_mapping(
            project_id=project_id,
            service_id=service_id,
            repo_id=payload.repo_id,
            repo_url=payload.repo_url,
            branch=payload.branch,
            path_prefix=payload.path_prefix,
        )
    except RemediationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/projects/{project_id}/incidents", response_model=list[RuntimeIncidentResponse])
def list_project_incidents(project_id: str) -> list[RuntimeIncidentResponse]:
    _ensure_project_exists(project_id)
    return RuntimeStore().list_project_incidents(project_id)


@router.get(
    "/projects/{project_id}/auto-correction-policy",
    response_model=AutoCorrectionPolicyResponse,
)
def get_auto_correction_policy(project_id: str) -> AutoCorrectionPolicyResponse:
    _ensure_project_exists(project_id)
    return RuntimeStore().get_auto_correction_policy(project_id)


@router.put(
    "/projects/{project_id}/auto-correction-policy",
    response_model=AutoCorrectionPolicyResponse,
)
def save_auto_correction_policy(
    project_id: str,
    payload: AutoCorrectionPolicyUpdateRequest,
) -> AutoCorrectionPolicyResponse:
    _ensure_project_exists(project_id)
    return RuntimeStore().upsert_auto_correction_policy(
        project_id=project_id,
        restart_unhealthy_container_enabled=payload.restart_unhealthy_container_enabled,
        min_confidence=payload.min_confidence,
        max_runs_per_hour=payload.max_runs_per_hour,
        allowed_services=payload.allowed_services,
        require_human_approval=payload.require_human_approval,
    )


def _ensure_project_exists(project_id: str) -> None:
    if not RuntimeStore().project_exists(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
