import time
from collections.abc import Callable
from typing import Any

import requests


class BackendClient:
    def __init__(self, backend_url: str, api_key: str) -> None:
        self.backend_url = backend_url
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Content-Type": "application/json",
                "X-Agent-API-Key": api_key,
            }
        )

    def register(self, payload: dict[str, Any]) -> str:
        response = self._request(lambda: self.session.post(f"{self.backend_url}/api/agents/register", json=payload))
        data = response.json()
        return str(data["agent_id"])

    def heartbeat(self, payload: dict[str, Any]) -> None:
        self._request(lambda: self.session.post(f"{self.backend_url}/api/agents/heartbeat", json=payload))

    def send_container_snapshots(self, payload: dict[str, Any]) -> None:
        self._request(
            lambda: self.session.post(f"{self.backend_url}/api/telemetry/containers", json=payload),
            raise_on_not_found=False,
        )

    def send_log_batch(self, payload: dict[str, Any]) -> None:
        self._request(
            lambda: self.session.post(f"{self.backend_url}/api/telemetry/logs", json=payload),
            raise_on_not_found=False,
        )

    def send_metrics(self, payload: dict[str, Any]) -> None:
        self._request(
            lambda: self.session.post(f"{self.backend_url}/api/telemetry/metrics", json=payload),
            raise_on_not_found=False,
        )

    def poll_actions(self, agent_id: str) -> list[dict[str, Any]]:
        response = self._request(
            lambda: self.session.get(f"{self.backend_url}/api/agents/actions", params={"agent_id": agent_id}),
            raise_on_not_found=False,
        )
        if response.status_code == 404:
            return []
        return list(response.json())

    def report_action_result(
        self,
        action_id: str,
        payload: dict[str, Any],
    ) -> None:
        self._request(
            lambda: self.session.post(
                f"{self.backend_url}/api/remediation/actions/{action_id}/result",
                json=payload,
            ),
            raise_on_not_found=False,
        )

    def _request(
        self,
        call: Callable[[], requests.Response],
        *,
        attempts: int = 3,
        raise_on_not_found: bool = True,
    ) -> requests.Response:
        last_error: Exception | None = None
        for attempt in range(1, attempts + 1):
            try:
                response = call()
                if response.status_code == 404 and not raise_on_not_found:
                    print(f"Backend endpoint not available yet: {response.url}", flush=True)
                    return response
                response.raise_for_status()
                return response
            except requests.RequestException as exc:
                last_error = exc
                if attempt == attempts:
                    break
                time.sleep(min(2**attempt, 10))
        raise RuntimeError(f"Backend request failed after {attempts} attempts: {last_error}") from last_error
