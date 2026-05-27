import os
from pathlib import Path


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://codeassist:codeassist@localhost:5432/codeassist",
)
STORAGE_DIR = Path(os.getenv("STORAGE_DIR", "storage"))
REPO_STORAGE_DIR = STORAGE_DIR / "repos"
