# CodeAssist

CodeAssist is an AI Engineering Ops platform with two connected workflows:

- **Source Mode** indexes GitHub repositories, stores code chunks in PostgreSQL + pgvector, and answers codebase questions with file citations.
- **Runtime Mode** runs a lightweight Docker agent, ingests container telemetry, detects incidents, performs root-cause analysis, maps services back to source repos, and supports policy-gated remediation.

Live demo links:

- App: https://d1femwt9slkevk.cloudfront.net/
- Short URL: https://shorturl.at/t59If

## Features

- Repository indexing for public GitHub repos.
- Code Q&A using OpenAI or local Llama/Ollama fallback.
- Docker agent registration, heartbeat, container snapshots, logs, and metrics ingestion.
- Rule-based incident detection for exited/restarting containers, restart spikes, repeated errors, and high CPU.
- Root-cause reports that combine runtime logs, metrics, container snapshots, and mapped source code chunks.
- Service-to-repo mapping from Runtime Mode back to indexed Source Mode repos.
- Manual remediation through agent-executed `restart_container` actions.
- Policy-gated auto-correction with safe defaults and full audit logging.
- Serverless AWS assets for S3 + CloudFront, API Gateway + Lambda, SQS, and RDS Postgres + pgvector.

## Architecture

```mermaid
flowchart LR
    User["User Browser"] --> Frontend["Next.js Frontend"]
    Frontend --> API["FastAPI Backend"]

    subgraph Source["Source Mode"]
        API --> RepoIndex["Repository Indexing"]
        RepoIndex --> GitHub["GitHub Repository"]
        RepoIndex --> Embeddings["OpenAI or Local Hash Embeddings"]
        Embeddings --> DB["PostgreSQL + pgvector"]
        API --> Chat["Code Q&A"]
        Chat --> DB
        Chat --> LLM["OpenAI or Local Llama"]
    end

    subgraph Runtime["Runtime Mode"]
        Agent["Docker Agent"] --> API
        Agent --> Docker["Host Docker Daemon"]
        API --> Telemetry["Telemetry Ingestion"]
        Telemetry --> DB
        API --> Detector["Incident Detection"]
        Detector --> RCA["Root-Cause Analysis"]
        RCA --> DB
        RCA --> LLM
        RCA --> Policy["Auto-Correction Policy"]
        Policy --> Action["Remediation Action Queue"]
        Action --> Agent
        Agent --> Result["Action Result"]
        Result --> API
    end

    DB --> Mapping["Service-to-Repo Mapping"]
    Mapping --> RCA
```

## Project Layout

```text
.
|-- backend/          FastAPI API, stores, incident/RCA/remediation logic
|-- frontend/         Next.js Source Mode and Runtime Mode UI
|-- docker-agent/     Python Docker agent that runs next to Docker workloads
|-- docs/             Deployment and API notes
|-- infra/            AWS serverless infrastructure
|-- scripts/          Deployment helper scripts
`-- docker-compose.yml
```

## Quick Start

Create local env files:

```powershell
copy .env.example .env
copy backend\.env.example backend\.env
copy frontend\.env.example frontend\.env.local
copy docker-agent\.env.example docker-agent\.env
```

Run the app:

```powershell
docker compose up --build
```

Local URLs:

- Frontend: http://localhost:3000
- Backend: http://localhost:8000
- Health check: http://localhost:8000/health

For local development without Docker:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

```powershell
cd frontend
npm install
npm run dev
```

## Environment Files

Root `.env.example` is for Docker Compose. Service-specific examples live in:

- `backend/.env.example`
- `frontend/.env.example`
- `docker-agent/.env.example`

Important variables:

```text
OPENAI_API_KEY=
DATABASE_URL=postgresql://codeassist:codeassist@localhost:5432/codeassist
AGENT_API_KEY=change-me-for-demo
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

OpenAI is optional for demos. If it is not configured, Source Mode can still use local hash embeddings and Runtime Mode will store fallback RCA reports.

## Docker Agent

The Docker agent runs in a container and mounts the host Docker socket:

```bash
docker build -t codeassist-docker-agent ./docker-agent

docker run --rm \
  --name codeassist-docker-agent \
  -e AIOPS_BACKEND_URL=http://host.docker.internal:8000 \
  -e AIOPS_API_KEY=change-me-for-demo \
  -e AIOPS_PROJECT_ID=PROJECT_ID_FROM_DB \
  -v /var/run/docker.sock:/var/run/docker.sock \
  codeassist-docker-agent
```

On Linux, add:

```bash
--add-host=host.docker.internal:host-gateway
```

## Agent API Docs

Agent requests authenticate with:

```http
X-Agent-API-Key: <AGENT_API_KEY>
```

### Register Agent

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

### Heartbeat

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

### Telemetry

```http
POST /api/telemetry/containers
POST /api/telemetry/logs
POST /api/telemetry/metrics
```

Telemetry payloads include `project_id`, `agent_id`, a request timestamp, and container/log/metric batches.

### Remediation Polling

```http
GET /api/agents/actions?agent_id=agent-1
```

Returns pending actions claimed by the agent. Supported action:

```json
{
  "action_type": "restart_container",
  "payload": {
    "container_id": "..."
  }
}
```

### Remediation Result

```http
POST /api/remediation/actions/{action_id}/result
Content-Type: application/json

{
  "agent_id": "agent-1",
  "status": "succeeded",
  "result": "Restarted container api."
}
```

## Auto-Remediation Safety

CodeAssist never gives the backend direct Docker access. Remediation is always executed by the Docker agent on the host where the container was observed.

Safety controls:

- Auto-correction is OFF by default.
- Human approval is required by default.
- Only `restart_container` is supported.
- Medium/high-risk actions are never auto-executed.
- A container must have been discovered by the same project and agent.
- The same container cannot be restarted more than 3 times/hour.
- Policies can restrict allowed services, minimum RCA confidence, and max runs/hour.
- Every allow, block, queue, claim, and result decision is written to `audit_logs`.

If policy blocks auto-correction, the Incidents page shows the RCA recommendation with an Approve button for manual remediation.

## EC2 Docker Deployment Notes

For a simple portfolio deployment on EC2:

1. Launch an Ubuntu EC2 instance.
2. Install Docker and Docker Compose.
3. Clone this repo.
4. Copy `.env.example` to `.env` and set `OPENAI_API_KEY`, `AGENT_API_KEY`, and public API/frontend URLs.
5. Run `docker compose up --build -d`.
6. Point a security group at ports `80`/`443` for a reverse proxy, or expose `3000` and `8000` for a temporary demo.
7. Run the Docker agent on the Docker host with `/var/run/docker.sock` mounted.

For production, put Nginx or Caddy in front of the frontend/backend, terminate TLS, use a managed Postgres with pgvector, rotate `AGENT_API_KEY`, and restrict backend ingress.

## Render Deployment

The root `render.yaml` defines the frontend and backend as Docker web services, plus a private Render Postgres database with pgvector support. In Render, create a Blueprint from this repository and deploy it. The generated `AGENT_API_KEY` is available in the backend service's environment settings.

The Blueprint uses free plans for demos. Render's free web services sleep when idle, and its free Postgres database expires after 30 days; don't use this setup for durable production data.

## Demo GIF / Video Placeholder

Suggested demo flow to record:

1. Index a GitHub repo in Source Mode.
2. Ask “Where is request handling implemented?” and show file citations.
3. Open Runtime Mode and show connected Docker agent/services.
4. Map a service to the indexed repo.
5. Trigger or show an incident.
6. Open the root-cause report with runtime evidence and relevant source files.
7. Show manual restart approval or policy-gated auto-correction settings.

Add the final asset here:

```markdown
![CodeAssist demo](docs/assets/codeassist-demo.gif)
```

## Tests

Backend:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests
```

Frontend:

```powershell
cd frontend
npm.cmd run lint
npm.cmd run build
```

## AWS Serverless Notes

The serverless deployment path is documented in `docs/serverless-aws.md` and uses:

- Frontend: S3 + CloudFront
- Backend: API Gateway + Lambda
- Indexing: SQS + Lambda worker
- Database: RDS PostgreSQL + pgvector

The EC2 Docker path is simpler for demos; the serverless path is better for showing cloud architecture depth.
