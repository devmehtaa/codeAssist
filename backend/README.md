# Backend

FastAPI service for cloning repositories, chunking code, embedding chunks, storing vectors in PostgreSQL/pgvector, retrieving relevant chunks, and generating answers.

The API supports two AI providers:

- `openai`: OpenAI embeddings and chat when `OPENAI_API_KEY` is set.
- `llama`: free/offline mode with local hash embeddings and an Ollama-compatible Llama chat model at `OLLAMA_BASE_URL`.

For local Llama answers, install Ollama and run:

```bash
ollama pull llama3.1
ollama serve
```

If local answers time out on slower machines, set `OLLAMA_TIMEOUT_SECONDS=300` or use a smaller model such as `llama3.2:1b`.

Run from this folder:

```bash
docker compose up -d postgres
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```
