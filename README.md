# Codebase Assistant

A GitHub repository understanding assistant. Paste a repo URL, index the source files, then ask questions like "Where is authentication handled?" or "Explain the payment flow." The backend retrieves relevant chunks and answers with file references.

## Stack

- Frontend: Next.js, Tailwind CSS
- Backend: FastAPI
- RAG: LangChain, OpenAI
- Vector store: ChromaDB for the MVP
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

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```

Set `OPENAI_API_KEY` in `backend/.env` for real OpenAI embeddings and LLM answers. Without it, the app uses a deterministic local hash embedding fallback and returns relevant chunks instead of a synthesized answer.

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

## API

### Index a repository

```http
POST /repos/index
Content-Type: application/json

{
  "repo_url": "https://github.com/user/project"
}
```

Response:

```json
{
  "repo_id": "abc123",
  "repo_url": "https://github.com/user/project",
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

- ChromaDB is used for the MVP because it is quick to run locally.
- The vector database is persisted under `backend/storage/chroma`.
- Cloned repositories are stored under `backend/storage/repos`.
- Tree-sitter and pgvector are natural next steps once the MVP behavior is proven.
