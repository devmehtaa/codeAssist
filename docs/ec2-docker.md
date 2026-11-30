# EC2 Docker Deployment

This is the simplest deployment path for a portfolio/demo environment.

## 1. Prepare EC2

Use Ubuntu 22.04 or newer.

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-plugin git
sudo usermod -aG docker $USER
```

Log out and back in so the Docker group change applies.

## 2. Clone and Configure

```bash
git clone <your-repo-url> codeassist
cd codeassist
cp .env.example .env
```

Edit `.env`:

```text
OPENAI_API_KEY=
AGENT_API_KEY=replace-with-a-long-random-value
NEXT_PUBLIC_API_BASE_URL=http://<EC2_PUBLIC_IP>:8000
ALLOWED_ORIGINS=http://<EC2_PUBLIC_IP>:3000
```

## 3. Start the App

```bash
docker compose up --build -d
docker compose logs -f backend
```

Open:

- Frontend: `http://<EC2_PUBLIC_IP>:3000`
- Backend health: `http://<EC2_PUBLIC_IP>:8000/health`

## 4. Run the Docker Agent

```bash
docker build -t codeassist-docker-agent ./docker-agent

docker run -d \
  --name codeassist-docker-agent \
  --restart unless-stopped \
  --add-host=host.docker.internal:host-gateway \
  -e AIOPS_BACKEND_URL=http://host.docker.internal:8000 \
  -e AIOPS_API_KEY=<AGENT_API_KEY> \
  -e AIOPS_PROJECT_ID=<PROJECT_ID> \
  -v /var/run/docker.sock:/var/run/docker.sock \
  codeassist-docker-agent
```

## 5. Production Hardening

- Put Caddy, Nginx, or an ALB in front of the app.
- Terminate TLS.
- Restrict security group ingress.
- Use RDS PostgreSQL with pgvector instead of local Postgres.
- Rotate `AGENT_API_KEY`.
- Keep auto-correction disabled until policies are reviewed.
