from datetime import UTC, datetime
from typing import Any

import docker
from docker.errors import APIError, DockerException, NotFound


class DockerCollector:
    def __init__(self) -> None:
        self.client = docker.from_env()

    def ping(self) -> None:
        self.client.ping()

    def docker_version(self) -> str | None:
        try:
            return self.client.version().get("Version")
        except DockerException:
            return None

    def running_containers(self) -> list[Any]:
        return self.client.containers.list()

    def container_snapshots(self) -> list[dict[str, Any]]:
        snapshots: list[dict[str, Any]] = []
        for container in self.running_containers():
            try:
                container.reload()
                attrs = container.attrs
                state = attrs.get("State", {})
                config = attrs.get("Config", {})
                network_settings = attrs.get("NetworkSettings", {})
                snapshots.append(
                    {
                        "container_id": container.id,
                        "container_name": container.name,
                        "image": _image_name(attrs),
                        "image_id": attrs.get("Image"),
                        "state": state.get("Status"),
                        "status": container.status,
                        "health_status": state.get("Health", {}).get("Status"),
                        "restart_count": state.get("RestartCount", 0),
                        "labels": config.get("Labels") or {},
                        "ports": network_settings.get("Ports") or {},
                        "captured_at": _now_iso(),
                    }
                )
            except (APIError, NotFound) as exc:
                print(f"Skipping container snapshot: {exc}", flush=True)
        return snapshots

    def log_batches(self, tail_lines: int) -> list[dict[str, Any]]:
        batches: list[dict[str, Any]] = []
        for container in self.running_containers():
            try:
                logs = container.logs(tail=tail_lines, timestamps=True).decode("utf-8", errors="replace")
                lines = [line for line in logs.splitlines() if line.strip()]
                batches.append(
                    {
                        "container_id": container.id,
                        "container_name": container.name,
                        "lines": lines,
                        "captured_at": _now_iso(),
                    }
                )
            except (APIError, NotFound) as exc:
                print(f"Skipping container logs: {exc}", flush=True)
        return batches

    def restart_container(self, container_id: str) -> str:
        try:
            container = self.client.containers.get(container_id)
            container.restart()
            return f"Restarted container {container.name} ({container_id})."
        except NotFound as exc:
            raise RuntimeError(f"Container {container_id} was not found on this Docker host.") from exc
        except APIError as exc:
            raise RuntimeError(f"Docker failed to restart container {container_id}: {exc}") from exc


def _image_name(attrs: dict[str, Any]) -> str | None:
    repo_tags = attrs.get("RepoTags")
    if repo_tags:
        return repo_tags[0]
    config_image = attrs.get("Config", {}).get("Image")
    return str(config_image) if config_image else None


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()
