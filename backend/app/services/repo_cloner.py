import hashlib
import os
import shutil
import stat
from pathlib import Path
from urllib.parse import urlparse

from git import Repo

from app.core.settings import REPO_STORAGE_DIR

CLONE_ROOT = REPO_STORAGE_DIR


def repo_id_for_url(repo_url: str) -> str:
    return hashlib.sha1(repo_url.encode("utf-8")).hexdigest()[:12]


def clone_repository(repo_url: str) -> tuple[str, Path]:
    repo_id = repo_id_for_url(repo_url)
    target_path = CLONE_ROOT / repo_id
    if target_path.exists():
        _remove_tree(target_path)

    CLONE_ROOT.mkdir(parents=True, exist_ok=True)
    Repo.clone_from(repo_url, target_path, depth=1)
    return repo_id, target_path


def repo_name_from_url(repo_url: str) -> str:
    parsed = urlparse(repo_url)
    return Path(parsed.path).stem or "repository"


def _remove_tree(path: Path) -> None:
    shutil.rmtree(path, onerror=_handle_remove_readonly)


def _handle_remove_readonly(function, path, _exc_info) -> None:
    os.chmod(path, stat.S_IWRITE)
    function(path)
