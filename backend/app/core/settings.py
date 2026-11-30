import os
from pathlib import Path


def _csv_env(name: str, default: str) -> list[str]:
    return [value.strip() for value in os.getenv(name, default).split(",") if value.strip()]


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://codeassist:codeassist@localhost:5432/codeassist",
)
STORAGE_DIR = Path(os.getenv("STORAGE_DIR", "storage"))
REPO_STORAGE_DIR = STORAGE_DIR / "repos"
INDEX_QUEUE_URL = os.getenv("INDEX_QUEUE_URL", "")
AGENT_API_KEY = os.getenv("AGENT_API_KEY", "")
ALLOWED_ORIGINS = _csv_env(
    "ALLOWED_ORIGINS",
    "http://localhost:3000,http://127.0.0.1:3000",
)
