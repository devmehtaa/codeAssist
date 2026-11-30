from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.api import repo_routes, runtime_routes
from app.db.runtime_store import RemediationError
from app.main import app
from app.models.schemas import ServiceRepoMappingResponse


client = TestClient(app)


class FakeVectorStore:
    def list_repos(self):
        now = datetime(2026, 6, 14, 12, 0, tzinfo=timezone.utc)
        return [
            {
                "id": "repo-1",
                "url": "https://github.com/example/api",
                "created_at": now,
                "updated_at": now,
                "file_count": 12,
                "chunk_count": 44,
            }
        ]


class FakeRuntimeStore:
    mapping_error: RemediationError | None = None
    saved = None

    def project_exists(self, project_id: str) -> bool:
        return project_id == "project-1"

    def get_service_repo_mapping(self, **_kwargs):
        return _mapping()

    def upsert_service_repo_mapping(self, **kwargs):
        self.__class__.saved = kwargs
        if self.mapping_error:
            raise self.mapping_error
        return _mapping(repo_id=kwargs["repo_id"], repo_url=kwargs["repo_url"])


def setup_function() -> None:
    FakeRuntimeStore.mapping_error = None
    FakeRuntimeStore.saved = None
    repo_routes.VectorStore = FakeVectorStore
    runtime_routes.RuntimeStore = FakeRuntimeStore


def test_lists_indexed_repositories() -> None:
    response = client.get("/repos")

    assert response.status_code == 200
    assert response.json()[0]["id"] == "repo-1"
    assert response.json()[0]["chunk_count"] == 44


def test_saves_service_repo_mapping() -> None:
    response = client.put(
        "/api/runtime/projects/project-1/services/svc-1/repo-mapping",
        json={"repo_id": "repo-1", "repo_url": "https://github.com/example/api"},
    )

    assert response.status_code == 200
    assert response.json()["repo_id"] == "repo-1"
    assert FakeRuntimeStore.saved["project_id"] == "project-1"
    assert FakeRuntimeStore.saved["service_id"] == "svc-1"


def test_gets_existing_service_repo_mapping() -> None:
    response = client.get("/api/runtime/projects/project-1/services/svc-1/repo-mapping")

    assert response.status_code == 200
    assert response.json()["repo_url"] == "https://github.com/example/api"


def test_save_mapping_rejects_unknown_repo() -> None:
    FakeRuntimeStore.mapping_error = RemediationError("Indexed repository not found.", 404)

    response = client.put(
        "/api/runtime/projects/project-1/services/svc-1/repo-mapping",
        json={"repo_id": "missing-repo"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Indexed repository not found."


def _mapping(repo_id: str = "repo-1", repo_url: str = "https://github.com/example/api") -> ServiceRepoMappingResponse:
    now = datetime(2026, 6, 14, 12, 0, tzinfo=timezone.utc)
    return ServiceRepoMappingResponse(
        id=1,
        project_id="project-1",
        service_id="svc-1",
        repo_id=repo_id,
        repo_url=repo_url,
        branch=None,
        path_prefix=None,
        created_at=now,
        updated_at=now,
    )
