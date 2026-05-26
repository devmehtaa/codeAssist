# Backend

FastAPI service for cloning repositories, chunking code, embedding chunks, storing vectors in ChromaDB, retrieving relevant chunks, and generating answers.

Run from this folder:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```
