import socket
import time
from datetime import UTC, datetime

from docker.errors import DockerException

from aiops_agent import __version__
from aiops_agent.client import BackendClient
from aiops_agent.config import AgentConfig, load_config
from aiops_agent.docker_collector import DockerCollector


def main() -> None:
    config = load_config()
    collector = DockerCollector()
    client = BackendClient(config.backend_url, config.api_key)

    agent_id = register_with_retry(config, client, collector)
    print(f"Registered docker agent {agent_id}", flush=True)

    while True:
        started_at = time.monotonic()
        try:
            run_once(config, client, collector, agent_id)
        except Exception as exc:
            print(f"Agent loop failed: {exc}", flush=True)

        elapsed = time.monotonic() - started_at
        time.sleep(max(config.interval_seconds - elapsed, 1))


def register_with_retry(config: AgentConfig, client: BackendClient, collector: DockerCollector) -> str:
    while True:
        try:
            collector.ping()
            return client.register(
                {
                    "project_id": config.project_id,
                    "hostname": socket.gethostname(),
                    "agent_version": __version__,
                    "environment": "docker",
                }
            )
        except (DockerException, RuntimeError) as exc:
            print(f"Registration failed, retrying in 10 seconds: {exc}", flush=True)
            time.sleep(10)


def run_once(
    config: AgentConfig,
    client: BackendClient,
    collector: DockerCollector,
    agent_id: str,
) -> None:
    snapshots = collector.container_snapshots()
    timestamp = datetime.now(UTC).isoformat()

    client.heartbeat(
        {
            "agent_id": agent_id,
            "status": "healthy",
            "containers_seen": len(snapshots),
            "timestamp": timestamp,
        }
    )

    client.send_container_snapshots(
        {
            "project_id": config.project_id,
            "agent_id": agent_id,
            "timestamp": timestamp,
            "containers": snapshots,
        }
    )

    client.send_log_batch(
        {
            "project_id": config.project_id,
            "agent_id": agent_id,
            "timestamp": timestamp,
            "batches": collector.log_batches(config.log_tail_lines),
        }
    )

    execute_pending_actions(client, collector, agent_id)


def execute_pending_actions(client: BackendClient, collector: DockerCollector, agent_id: str) -> None:
    actions = client.poll_actions(agent_id)
    for action in actions:
        action_id = str(action["id"])
        action_type = action.get("action_type")
        payload = action.get("payload") or {}
        try:
            if action_type != "restart_container":
                raise RuntimeError(f"Unsupported action type: {action_type}")
            container_id = str(payload["container_id"])
            result = collector.restart_container(container_id)
            client.report_action_result(
                action_id,
                {
                    "agent_id": agent_id,
                    "status": "succeeded",
                    "result": result,
                },
            )
        except Exception as exc:
            client.report_action_result(
                action_id,
                {
                    "agent_id": agent_id,
                    "status": "failed",
                    "error": str(exc),
                },
            )


if __name__ == "__main__":
    main()
