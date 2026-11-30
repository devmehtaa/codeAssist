from fastapi import APIRouter, Header, HTTPException, status

from app.api.agent_routes import _validate_agent_api_key
from app.db.runtime_store import RemediationError, RuntimeStore
from app.models.schemas import (
    RemediationActionCreateRequest,
    RemediationActionResponse,
    RemediationActionResultRequest,
)


router = APIRouter(prefix="/api/remediation", tags=["remediation"])


@router.post("/actions", response_model=RemediationActionResponse)
def create_remediation_action(payload: RemediationActionCreateRequest) -> RemediationActionResponse:
    try:
        return RuntimeStore().create_remediation_action(
            project_id=payload.project_id,
            agent_id=payload.agent_id,
            service_id=payload.service_id,
            container_id=payload.container_id,
            action_type=payload.action_type,
            requested_by=payload.requested_by,
        )
    except RemediationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/actions/{action_id}/result", response_model=RemediationActionResponse)
def record_remediation_result(
    action_id: str,
    payload: RemediationActionResultRequest,
    x_agent_api_key: str = Header(default=""),
) -> RemediationActionResponse:
    _validate_agent_api_key(x_agent_api_key)
    action = RuntimeStore().record_remediation_result(
        action_id=action_id,
        agent_id=payload.agent_id,
        status=payload.status,
        result=payload.result,
        error=payload.error,
    )
    if action is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Remediation action not found.")
    return action
