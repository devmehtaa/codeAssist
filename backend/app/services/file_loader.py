from dataclasses import dataclass
from pathlib import Path


INDEX_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".java",
    ".cpp",
    ".c",
    ".go",
    ".rs",
    ".md",
    ".yaml",
    ".yml",
    ".json",
    ".sql",
}

IGNORE_DIRS = {
    ".git",
    "node_modules",
    "venv",
    ".venv",
    "dist",
    "build",
    "__pycache__",
    ".next",
    ".turbo",
    "coverage",
}

IGNORE_FILES = {
    ".env",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
}

IGNORE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".pdf",
    ".zip",
    ".ico",
}


@dataclass(frozen=True)
class LoadedFile:
    path: Path
    relative_path: str
    language: str
    content: str


def language_for_path(path: Path) -> str:
    return {
        ".py": "python",
        ".js": "javascript",
        ".ts": "typescript",
        ".tsx": "typescript-react",
        ".jsx": "javascript-react",
        ".java": "java",
        ".cpp": "cpp",
        ".c": "c",
        ".go": "go",
        ".rs": "rust",
        ".md": "markdown",
        ".yaml": "yaml",
        ".yml": "yaml",
        ".json": "json",
        ".sql": "sql",
    }.get(path.suffix.lower(), "text")


def should_index(path: Path, repo_root: Path) -> bool:
    relative_parts = path.relative_to(repo_root).parts
    if any(part in IGNORE_DIRS for part in relative_parts[:-1]):
        return False
    if path.name in IGNORE_FILES:
        return False
    if path.suffix.lower() in IGNORE_EXTENSIONS:
        return False
    return path.suffix.lower() in INDEX_EXTENSIONS


def load_repository_files(repo_root: Path) -> list[LoadedFile]:
    loaded: list[LoadedFile] = []
    for path in repo_root.rglob("*"):
        if not path.is_file() or not should_index(path, repo_root):
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        if not content.strip():
            continue

        loaded.append(
            LoadedFile(
                path=path,
                relative_path=path.relative_to(repo_root).as_posix(),
                language=language_for_path(path),
                content=content,
            )
        )
    return loaded
