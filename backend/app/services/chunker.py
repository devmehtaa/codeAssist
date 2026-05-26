import re
from dataclasses import dataclass

from app.services.file_loader import LoadedFile


MAX_CHUNK_LINES = 120
OVERLAP_LINES = 12

SYMBOL_PATTERNS = {
    "python": re.compile(r"^\s*(async\s+def|def|class)\s+\w+"),
    "javascript": re.compile(r"^\s*(export\s+)?(async\s+)?(function|class)\s+\w+|^\s*(export\s+)?const\s+\w+\s*="),
    "typescript": re.compile(r"^\s*(export\s+)?(async\s+)?(function|class|interface|type)\s+\w+|^\s*(export\s+)?const\s+\w+\s*="),
    "typescript-react": re.compile(r"^\s*(export\s+)?(async\s+)?(function|class|interface|type)\s+\w+|^\s*(export\s+)?const\s+\w+\s*="),
    "javascript-react": re.compile(r"^\s*(export\s+)?(async\s+)?(function|class)\s+\w+|^\s*(export\s+)?const\s+\w+\s*="),
    "java": re.compile(r"^\s*(public|private|protected)?\s*(class|interface|enum|record|.*\))\s+"),
    "go": re.compile(r"^\s*(func|type)\s+\w+"),
    "rust": re.compile(r"^\s*(pub\s+)?(fn|struct|enum|impl|trait)\s+"),
    "cpp": re.compile(r"^\s*(class|struct|template|[\w:<>&*]+\s+\w+\s*\()"),
    "c": re.compile(r"^\s*[\w:<>&*]+\s+\w+\s*\("),
}


@dataclass(frozen=True)
class CodeChunk:
    repo_id: str
    file_path: str
    language: str
    start_line: int
    end_line: int
    content: str

    @property
    def metadata(self) -> dict[str, str | int]:
        return {
            "repo_id": self.repo_id,
            "file_path": self.file_path,
            "language": self.language,
            "start_line": self.start_line,
            "end_line": self.end_line,
        }


def chunk_file(repo_id: str, loaded_file: LoadedFile) -> list[CodeChunk]:
    lines = loaded_file.content.splitlines()
    if len(lines) <= MAX_CHUNK_LINES:
        return [_make_chunk(repo_id, loaded_file, lines, 1, len(lines))]

    boundaries = _find_symbol_boundaries(lines, loaded_file.language)
    if len(boundaries) > 1:
        return _chunk_by_boundaries(repo_id, loaded_file, lines, boundaries)

    return _chunk_by_windows(repo_id, loaded_file, lines)


def chunk_files(repo_id: str, files: list[LoadedFile]) -> list[CodeChunk]:
    chunks: list[CodeChunk] = []
    for loaded_file in files:
        chunks.extend(chunk_file(repo_id, loaded_file))
    return chunks


def _find_symbol_boundaries(lines: list[str], language: str) -> list[int]:
    pattern = SYMBOL_PATTERNS.get(language)
    if pattern is None:
        return []
    return [index for index, line in enumerate(lines) if pattern.search(line)]


def _chunk_by_boundaries(
    repo_id: str,
    loaded_file: LoadedFile,
    lines: list[str],
    boundaries: list[int],
) -> list[CodeChunk]:
    chunks: list[CodeChunk] = []
    for idx, start in enumerate(boundaries):
        end = boundaries[idx + 1] if idx + 1 < len(boundaries) else len(lines)
        section = lines[start:end]
        if len(section) > MAX_CHUNK_LINES:
            chunks.extend(_chunk_by_windows(repo_id, loaded_file, section, start_offset=start))
        else:
            chunks.append(_make_chunk(repo_id, loaded_file, section, start + 1, end))
    return chunks


def _chunk_by_windows(
    repo_id: str,
    loaded_file: LoadedFile,
    lines: list[str],
    start_offset: int = 0,
) -> list[CodeChunk]:
    chunks: list[CodeChunk] = []
    step = MAX_CHUNK_LINES - OVERLAP_LINES
    for start in range(0, len(lines), step):
        end = min(start + MAX_CHUNK_LINES, len(lines))
        section = lines[start:end]
        chunks.append(
            _make_chunk(
                repo_id,
                loaded_file,
                section,
                start_offset + start + 1,
                start_offset + end,
            )
        )
        if end == len(lines):
            break
    return chunks


def _make_chunk(
    repo_id: str,
    loaded_file: LoadedFile,
    lines: list[str],
    start_line: int,
    end_line: int,
) -> CodeChunk:
    return CodeChunk(
        repo_id=repo_id,
        file_path=loaded_file.relative_path,
        language=loaded_file.language,
        start_line=start_line,
        end_line=end_line,
        content="\n".join(lines),
    )
