# Kestrel

A self-hosted "chat with your documents" app. You upload PDFs, Word files or text, it splits and indexes them, and you can ask questions and get answers with the sources they came from.

The part I cared most about is that the AI side isn't hard-coded. You can switch the model, the embedding model and the retrieval settings from the UI, and there's a monitoring page that shows every question, how long it took, how many tokens it used and whether it failed.

## What's in it

- **Backend:** Python, FastAPI, LangChain
- **Vector store:** Chroma (runs as its own container)
- **Database:** PostgreSQL, used for settings, document records and the query log
- **Frontend:** React + TypeScript (Vite), Recharts for the dashboard
- **Models:** OpenAI, Anthropic, Azure OpenAI or Ollama. There's also an offline demo mode that needs no API key (more on that below)

Everything runs in Docker with one `docker compose up`.

```
 browser ──> frontend (nginx) ──/api──> backend (FastAPI)
                                          │      │
                                   Postgres      Chroma
                                          │
                                OpenAI / Anthropic / Azure / Ollama
```

## Running it

You need Docker with Compose v2.

```bash
cp .env.example .env
# open .env and set SECRET_KEY to something random, e.g.
# python -c "import secrets; print(secrets.token_urlsafe(32))"

docker compose up -d --build
```

Then open http://localhost:8080. If 8080 is already taken on your machine, set `WEB_PORT` in `.env`.

The first build takes a few minutes, mostly because of the Chroma client's dependencies.

### Trying it without an API key

A fresh install starts in **demo mode**. Embeddings are plain word hashing, and the "answer" is the best-matching sentences from your documents rather than generated text. It isn't smart, but it lets you check the whole flow (upload, indexing, retrieval, sources, monitoring) before you plug in a real model.

### Using a real model

1. Go to **AI settings**.
2. Under Providers, paste your API key (or the endpoint, for Azure and Ollama) and save.
3. Pick the chat provider and model at the top, and the embedding provider/model under Retrieval.
4. Save, then hit **Run test**. It sends one tiny prompt and one embedding request so you know the key works.
5. If you changed the embedding model, go to Documents and click **Re-index all**. Vectors from different embedding models can't be mixed, so each model gets its own Chroma collection.

Keys are encrypted with `SECRET_KEY` before they go into Postgres. If you'd rather not store them in the database, you can set `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` in `.env` instead and leave the field empty in the UI.

### Local models with Ollama

```bash
docker compose --profile ollama up -d
docker compose exec ollama ollama pull llama3.1
docker compose exec ollama ollama pull nomic-embed-text
```

Then choose Ollama for both chat and embeddings in the settings page. It's slow on CPU, but it works fully offline.

## How a question is answered

1. The question is embedded and the top *k* chunks are fetched from Chroma (`top_k` is set in the UI).
2. The chunks go into the system prompt under a "Context:" heading, along with the last few chat turns.
3. The answer is streamed back to the browser over server-sent events, token by token.
4. When it finishes (or fails, or the user hits stop), a row is written to `query_logs` with latency, retrieval time, token counts and the sources used. The monitoring page is built from that table.

The thumbs up/down buttons under an answer update the same row, which is how the "Helpful" number on the dashboard is calculated.

## Project layout

```
backend/
  app/
    main.py            app setup, health check
    models.py          SQLAlchemy tables
    schemas.py         request/response models
    crypto.py          encrypting provider keys
    rag/
      providers.py     builds the LangChain chat model / embeddings from settings
      vectorstore.py   Chroma collections
      ingest.py        file loading, splitting, indexing
      chain.py         retrieval + streaming answer + logging
      demo.py          the offline demo provider
    routers/           chat, documents, settings, monitoring
frontend/
  src/
    api.ts             API client and the SSE reader
    pages/             Chat, Documents, Settings, Monitoring
docker-compose.yml
```

## Developing without Docker

Start just the databases in Docker and run the rest locally:

```bash
docker compose up -d postgres chroma
```

Postgres and Chroma aren't published to the host by default, so for local development add a `ports:` entry to each (`5432:5432` for Postgres, `8001:8000` for Chroma), then:

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # .venv\Scripts\activate on Windows
pip install -r requirements.txt
CHROMA_PORT=8001 uvicorn app.main:app --reload

cd frontend
npm install
npm run dev        # http://localhost:5173, proxies /api to :8000
```

FastAPI's interactive API docs are at http://localhost:8000/docs.

## API

| Method | Path | |
|---|---|---|
| POST | `/api/chat` | ask a question, streams `sources`, `token`, `done`/`error` events |
| POST | `/api/chat/{id}/feedback` | `{ "rating": 1 \| -1 \| 0 }` |
| GET / POST | `/api/documents` | list / upload (multipart, field `files`) |
| DELETE | `/api/documents/{id}` | removes the file and its chunks |
| POST | `/api/documents/reindex` | re-embed everything with the current settings |
| GET / PUT | `/api/settings` | model and retrieval settings |
| GET / PUT | `/api/settings/providers[/{name}]` | provider keys and endpoints |
| POST | `/api/settings/test` | one test call to the chat model and embeddings |
| GET | `/api/monitoring/summary?days=7` | totals, daily series, per-model numbers |
| GET | `/api/monitoring/logs` | recent questions, filter with `?status=error` |

## Known limitations / next steps

- **No login.** It's meant for a single user or a trusted network. Before putting it on the internet I'd add auth, at minimum on the settings endpoints, since they hold API keys.
- Tables are created on startup with `create_all`. That's fine for now, but schema changes would need Alembic migrations.
- Indexing runs in FastAPI background tasks. For large batches of files a proper queue (Celery, RQ, arq) would be better.
- Scanned PDFs have no text layer, so they fail to index. OCR isn't included.
- No cost tracking yet, only token counts. Prices change too often to hard-code.
