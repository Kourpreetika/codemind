# Deployment

CodeMind AI runs as three pieces: PostgreSQL with pgvector, the FastAPI service, and the React UI. Local development starts them separately. The Compose stack profile builds and runs all three together.

The assistant does not modify or execute repository code. API keys stay in the environment. Do not bake `GEMINI_API_KEY`, `JINA_API_KEY`, or `GITHUB_TOKEN` into an image.

## Local development

From the repository root:

```bash
cp .env.example .env
docker compose up -d
python3.12 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
cd backend && .venv/bin/alembic upgrade head
```

Then, in two terminals:

```bash
cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8010
cd frontend && npm install && npm run dev
```

- UI: http://127.0.0.1:5173
- API health: http://127.0.0.1:8010/api/health

`docker compose up -d` starts only PostgreSQL, on host port 5433. The API and the Vite server stay on the host so code changes reload. Stop the local API before using host port 8010 for the stack profile.

## Compose stack

The `stack` profile builds the API image and an nginx image that serves the UI and proxies `/api` to the API.

```bash
docker compose --profile stack up -d --build
```

- UI: http://127.0.0.1:8080
- API health: http://127.0.0.1:8010/api/health

If 8010 or 8080 is already taken:

```bash
API_PORT=8012 WEB_PORT=8088 docker compose --profile stack up -d --build
```

The API container runs `alembic upgrade head` before Uvicorn. Clones are stored in the `codemind_workspace` volume. With `JINA_API_KEY` and `GEMINI_API_KEY` empty, embeddings and answers use the local paths described in the README. The first embedding or rerank downloads model files into the container.

Stop the API and UI containers without removing the database:

```bash
docker compose --profile stack stop api web
```

## Checks

```bash
curl -fsS http://127.0.0.1:8010/api/health
cd backend && .venv/bin/pytest
cd backend && .venv/bin/python -m app.evaluation
cd frontend && npx tsc --noEmit
```

Health returns HTTP 200 and `"status": "ok"` when PostgreSQL, pgvector, the schema, and the 768-dimension column all match. The evaluation command scores four labeled questions against a temporary repository and prints `retrieval evaluation 4/4`. It removes that repository when it finishes.

## What this deployment does not include

Private GitHub repositories, a process manager beyond Docker restart policy, and TLS. Put a reverse proxy in front of port 8080 when the UI is exposed beyond the machine.
