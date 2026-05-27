# Codebase Assistant

A GitHub repository understanding assistant. Paste a repo URL, index the source files, then ask questions like "Where is authentication handled?" or "Explain the payment flow." The backend retrieves relevant chunks and answers with file references.

## Stack

- Frontend: Next.js, Tailwind CSS
- Backend: FastAPI
- RAG: LangChain, OpenAI
- Vector store: PostgreSQL + pgvector
- Repository processing: GitPython

## Project Layout

```text
codebase-assistant/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── db/
│   │   ├── models/
│   │   ├── services/
│   │   └── main.py
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── app/
│   ├── components/
│   ├── .env.example
│   └── package.json
└── README.md
```

## Backend Setup

Start Postgres with pgvector first:

```bash
docker compose up -d postgres
```

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```

Set `OPENAI_API_KEY` in `backend/.env` for OpenAI embeddings and LLM answers.

You can also choose **Local Llama** in the UI for a free/offline mode. Local Llama uses deterministic local hash embeddings for retrieval and calls an Ollama-compatible local server for answers:

```bash
ollama pull llama3.1
ollama serve
```

Optional backend environment variables:

```text
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
OPENAI_CHAT_MODEL=gpt-4o-mini
OLLAMA_BASE_URL=http://localhost:11434
LLAMA_CHAT_MODEL=llama3.1 or llama3.2:1b
OLLAMA_TIMEOUT_SECONDS=300
DATABASE_URL=postgresql://codeassist:codeassist@localhost:5432/codeassist
STORAGE_DIR=storage
```

If OpenAI is not configured, OpenAI mode falls back to local hash embeddings and returns relevant chunks instead of a synthesized answer. If Local Llama is selected but Ollama is not running, the app also returns the relevant chunks with setup guidance.

Backend runs at:

```text
http://localhost:8000
```

Health check:

```bash
curl http://localhost:8000/health
```

## Frontend Setup

```bash
cd frontend
npm install
copy .env.example .env.local
npm run dev
```

Frontend runs at:

```text
http://localhost:3000
```

## Docker Compose

Run the full app with PostgreSQL/pgvector:

```bash
docker compose up --build
```

Services:

- Frontend: `http://localhost:3000`
- Backend: `http://localhost:8000`
- Postgres/pgvector: `localhost:5432`

## API

### Index a repository

```http
POST /repos/index
Content-Type: application/json

{
  "repo_url": "https://github.com/user/project",
  "ai_provider": "openai"
}
```

Response:

```json
{
  "repo_id": "abc123",
  "repo_url": "https://github.com/user/project",
  "ai_provider": "openai",
  "files_indexed": 42,
  "chunks_indexed": 128,
  "status": "indexed"
}
```

### Ask a question

```http
POST /chat
Content-Type: application/json

{
  "repo_id": "abc123",
  "question": "Where is authentication handled?",
  "ai_provider": "openai",
  "top_k": 6
}
```

Response includes an answer and source chunks with file path, language, line range, content, and score.

## Indexing Behavior

The loader ignores heavy or generated folders such as `.git`, `node_modules`, `venv`, `dist`, `build`, `__pycache__`, `.next`, and `coverage`.

Indexed extensions:

```text
.py .js .ts .tsx .jsx .java .cpp .c .go .rs .md .yaml .yml .json .sql
```

Chunk metadata:

```json
{
  "repo_id": "abc123",
  "file_path": "src/auth/login.py",
  "language": "python",
  "start_line": 10,
  "end_line": 45,
  "content": "def login_user(...): ..."
}
```

## Notes

- PostgreSQL with pgvector stores repos, files, chunks, metadata, and vectors.
- Cloned repositories are stored under `STORAGE_DIR/repos`.
- Tree-sitter chunking, background jobs, private repo auth, evals, and CI/CD deployment are natural next steps.
