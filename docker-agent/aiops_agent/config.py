import os
from dataclasses import dataclass


@dataclass(frozen=True)
class AgentConfig:
    backend_url: str
    api_key: str
    project_id: str
    interval_seconds: int = 30
    log_tail_lines: int = 100


def load_config() -> AgentConfig:
    backend_url = _required_env("AIOPS_BACKEND_URL").rstrip("/")
    api_key = _required_env("AIOPS_API_KEY")
    project_id = _required_env("AIOPS_PROJECT_ID")
    return AgentConfig(
        backend_url=backend_url,
        api_key=api_key,
        project_id=project_id,
        interval_seconds=int(os.getenv("AIOPS_INTERVAL_SECONDS", "30")),
        log_tail_lines=int(os.getenv("AIOPS_LOG_TAIL_LINES", "100")),
    )


def _required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is required")
    return value
