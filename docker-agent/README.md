# CodeAssist Docker Agent

Lightweight Runtime Mode agent that runs inside Docker and connects to the host Docker daemon through:

```text
/var/run/docker.sock
```

The agent:

- Registers with the backend.
- Sends heartbeat events every 30 seconds by default.
- Discovers running containers.
- Sends container snapshots.
- Tails recent container logs.
- Polls approved remediation actions.
- Executes `restart_container` locally through the Docker SDK.
- Reports remediation results back to the backend.

The backend never connects directly to customer Docker.

## Environment

```text
AIOPS_BACKEND_URL=http://host.docker.internal:8000
AIOPS_API_KEY=change-me-for-demo
AIOPS_PROJECT_ID=project-1
AIOPS_INTERVAL_SECONDS=30
AIOPS_LOG_TAIL_LINES=100
```

## Build

From the repo root:

```bash
docker build -t codeassist-docker-agent ./docker-agent
```

## Run

For a local backend running on your host:

```bash
docker run --rm \
  --name codeassist-docker-agent \
  -e AIOPS_BACKEND_URL=http://host.docker.internal:8000 \
  -e AIOPS_API_KEY=change-me-for-demo \
  -e AIOPS_PROJECT_ID=project-1 \
  -v /var/run/docker.sock:/var/run/docker.sock \
  codeassist-docker-agent
```

On Linux, if `host.docker.internal` is not available, add:

```bash
--add-host=host.docker.internal:host-gateway
```

## Security Note

Mounting `/var/run/docker.sock` gives the agent powerful access to the Docker host. Run it only with a trusted backend, a rotated `AIOPS_API_KEY`, and a project scoped to the workloads you want CodeAssist to observe.
