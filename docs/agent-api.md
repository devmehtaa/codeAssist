# Agent API

All agent endpoints require:

```http
X-Agent-API-Key: <AGENT_API_KEY>
```

## Register

```http
POST /api/agents/register
Content-Type: application/json

{
  "project_id": "project-1",
  "hostname": "docker-host-1",
  "agent_version": "0.1.0",
  "environment": "docker"
}
```

Returns:

```json
{
  "agent_id": "agent-1",
  "status": "registered"
}
```

## Heartbeat

```http
POST /api/agents/heartbeat
Content-Type: application/json

{
  "agent_id": "agent-1",
  "status": "healthy",
  "containers_seen": 5,
  "timestamp": "2026-06-14T12:00:00Z"
}
```

## Telemetry

```http
POST /api/telemetry/containers
POST /api/telemetry/logs
POST /api/telemetry/metrics
```

Telemetry payloads include `project_id`, `agent_id`, `timestamp`, and arrays of snapshots, log batches, or metrics.

## Poll Actions

```http
GET /api/agents/actions?agent_id=agent-1
```

The backend marks returned actions as `running`. Supported action:

```json
{
  "action_type": "restart_container",
  "payload": {
    "container_id": "..."
  }
}
```

## Report Action Result

```http
POST /api/remediation/actions/{action_id}/result
Content-Type: application/json

{
  "agent_id": "agent-1",
  "status": "succeeded",
  "result": "Restarted container api."
}
```

Failure:

```json
{
  "agent_id": "agent-1",
  "status": "failed",
  "error": "Container was not found on this Docker host."
}
```
