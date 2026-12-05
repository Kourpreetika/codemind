# CodeMind AI

CodeMind AI is a final-year project: a codebase assistant that indexes a public GitHub repository and answers questions from that source. The current build clones a repository, parses its symbols, stores a Jina vector for each chunk, searches those chunks, answers from the retrieved source, and opens a citation in a read-only editor. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md).

The assistant is designed to explain, search, and help debug. It does not modify or execute repository code.

## Requirements

- Python 3.12
- Node.js 20 or newer
- Docker with Compose

The database is published on **5433** and the API on **8010**, so this project does not take over a Postgres or API already using 5432 and 8000.

## Setup

```bash
cp .env.example .env
docker compose up -d
python3.12 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
backend/.venv/bin/alembic -c backend/alembic.ini upgrade head
```

Run Alembic from the `backend` directory if you prefer the shorter form:

```bash
cd backend
.venv/bin/alembic upgrade head
```

## Run

Three processes:

```bash
# API
cd backend
.venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8010

# UI
cd frontend
npm install
npm run dev
```

- UI: http://127.0.0.1:5173
- API docs: http://127.0.0.1:8010/docs
- Health: http://127.0.0.1:8010/api/health

The Vite dev server proxies `/api` to port 8010. A healthy check returns HTTP 200 and `"status": "ok"`. If PostgreSQL or the schema is unavailable, the same route returns HTTP 503 and names the failing check.

## Connect a repository

Open the Repositories page and submit a public URL such as `https://github.com/octocat/Hello-World`. The API clones it with Git, skips secrets, binaries, dependency folders, and files over `MAX_FILE_SIZE_BYTES`, then parses each file. Python uses the standard AST. The other supported languages use Tree-sitter. A file that cannot be parsed is stored as text chunks and labeled `text_fallback`. Chunks that do not already have a vector for `EMBEDDING_MODEL` are embedded in batches. A configured `JINA_API_KEY` uses the Jina API. An empty key runs the same model locally. Status finishes at `ready`. A repository left at `parsed` has symbols and no vectors yet; re-index it.

```bash
curl -sS -X POST http://127.0.0.1:8010/api/repositories/connect \
  -H 'Content-Type: application/json' \
  -d '{"github_url":"https://github.com/octocat/Hello-World"}'
```

## Search

Open the Search page, choose a repository whose status is `ready`, and enter a function name or a short description. The API embeds the query, combines vector similarity with keyword rank, and optionally reranks the shortlist. The response is the matching chunks with paths and line numbers. It does not generate an answer.

```bash
curl -sS -X POST http://127.0.0.1:8010/api/repositories/3/search \
  -H 'Content-Type: application/json' \
  -d '{"query":"Hello World"}'
```

## Ask a question

Open the Chat page, choose a ready repository, and ask what the code does, where a symbol is, or why an error might happen. The API retrieves chunks first. If none are close enough, it says the indexed context is insufficient. With `GEMINI_API_KEY` set, Gemini writes the answer from those chunks. With the key empty, the answer quotes the retrieved source. Each citation includes the path and line range. The assistant does not modify or run the repository.

```bash
curl -sS -X POST http://127.0.0.1:8010/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"repository_id":3,"message":"What does the README say?"}'
```

## Test

```bash
cd backend
.venv/bin/pytest
.venv/bin/python -m app.evaluation
cd ../frontend
npx tsc --noEmit
```

The evaluation command scores four labeled questions: two function names, one paraphrase, and one question the index cannot support. It prints `retrieval evaluation 4/4` and deletes the temporary repository.

Deployment, including the Compose stack profile, is in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Configuration

Copy `.env.example`. With `JINA_API_KEY` set, indexing calls the Jina API. With the key empty, indexing runs `jina-embeddings-v2-base-code` locally. With `GEMINI_API_KEY` set, answers call Gemini. With that key empty, answers quote the retrieved source.

`EMBEDDING_DIMENSIONS` must stay aligned with the `vector(768)` column created by the initial migration.
