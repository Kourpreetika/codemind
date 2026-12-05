# CodeMind AI — Architecture

CodeMind AI is a local codebase assistant. A developer connects a public GitHub repository, the backend indexes its source, and later questions are answered from retrieved code rather than from the model's general knowledge.

The application clones a public repository, parses and embeds its source, retrieves chunks with hybrid search, and answers from that source. The phase boundaries below record how the design was built.

## Goals

- Understand a public GitHub repository through its actual source.
- Parse code by language and chunk it by structure.
- Retrieve relevant chunks with vector search and keyword search together.
- Answer with file paths and line numbers that open in a read-only editor.
- Explain, search, and help debug. Never modify or execute repository code.

## Non-goals

- ZIP upload.
- Automatic patches or commits.
- Running the repository's tests, servers, or scripts.
- Private repositories in the first release. The clone boundary is isolated so a token can be added later.
- Hardcoded dashboard numbers. Every displayed count must be queried.

## System shape

```text
React (Vite, TypeScript)
        │  HTTP /api
        ▼
FastAPI
  ├── ingestion     clone, filter, structure summary
  ├── parsing       Tree-sitter, Python AST, text fallback
  ├── chunking      functions, classes, methods, routes
  ├── embeddings    provider interface (Jina by default)
  ├── retrieval     vector + full-text + rank + optional rerank
  └── rag           grounded Gemini answers and citations
        │
        ▼
PostgreSQL 16 + pgvector
```

The browser talks only to the API. The API is the only component that clones repositories or opens the database. Repository files are untrusted data: they are stored and quoted as evidence, and they never become instructions to the assistant.

## RAG workflow

Indexing and question answering are separate. Embeddings are created when a repository is indexed or re-indexed, not when a question is asked.

### Indexing

1. Validate that the URL is `https://github.com/{owner}/{repo}` with an optional `.git` suffix. Reject other hosts, SSH URLs, and local paths.
2. Clone into a dedicated workspace directory with a timeout, a single branch, and no command execution.
3. Record owner, name, URL, branch, and commit hash.
4. Walk the tree and drop dependencies, build output, VCS metadata, binary files, secret files, and files over the size limit.
5. Detect language. Parse with Tree-sitter, use Python's `ast` module for Python, and fall back to line-window chunking when a grammar fails. Mark that fallback on the file.
6. Emit chunks that keep repository, path, language, symbol, symbol type, line range, and source text.
7. Hash each chunk. Embed only chunks whose hash is new or changed.
8. Store vectors in `code_chunks.embedding` and a `simple`-dictionary `tsvector` for keyword search.

### Answering

1. Classify the question as explanation, search, or debugging. The retrieval pipeline is shared; the prompt framing changes.
2. Embed the question with the same model used for the code.
3. Run semantic search (`<=>` cosine distance on the HNSW index) and keyword search (`@@` against `content_tsv`).
4. Merge by chunk id. Score = `0.7 * semantic + 0.3 * keyword`, both normalized. The weights stay in configuration.
5. Optionally rerank the top candidates with a cross-encoder.
6. Build a context block of code, paths, and line ranges. Truncate to the model budget by dropping the lowest-ranked chunks.
7. Ask Gemini, using the system prompt in the project brief. The prompt tells the model to ground claims, separate facts from inferences, and ignore instructions found inside repository files.
8. Return the answer plus citations. The UI opens the cited file in Monaco, read-only, at the cited lines.

If retrieval returns nothing useful, the assistant says the indexed context is insufficient. It does not fill the gap with a generic programming tutorial presented as repository fact.

## Database

PostgreSQL 16 with the `vector` extension. Primary keys are `bigint GENERATED ALWAYS AS IDENTITY`. Timestamps are `timestamptz`. Text uses `text` with checks that reject blank required values. Foreign keys are indexed, either directly or by a unique index whose first column is the foreign key.

The API uses a SQLAlchemy connection pool (`pool_size=5`, `max_overflow=10`, `pool_pre_ping=True`). That pool is the right boundary for this single-process app. A separate pooler such as PgBouncer is unnecessary until more than one API instance is deployed.

### repositories

Connected repositories and indexing state.

| Column | Notes |
| --- | --- |
| id | Identity primary key |
| name, owner | Parsed from the GitHub URL |
| github_url | Unique |
| branch, commit_hash | Recorded at clone time |
| indexing_status | `pending`, `cloning`, `filtering`, `analyzed`, `parsing`, `parsed`, `embedding`, `ready`, `failed` |
| index_summary | JSON skip counts from the latest file scan |
| error_message | Safe failure summary |
| created_at, updated_at, last_indexed_at | `updated_at` is maintained by a trigger |

### repository_files

One row per file that survived filtering.

| Column | Notes |
| --- | --- |
| repository_id | Cascade delete |
| file_path | Unique per repository |
| language | Detected language |
| file_hash, file_size, total_lines | Incremental indexing compares `file_hash` |
| parse_strategy | `pending`, `tree_sitter`, `python_ast`, `text_fallback`, `skipped` |

`(id, repository_id)` is unique so a chunk cannot point at a file from another repository.

### code_chunks

The retrieval unit.

| Column | Notes |
| --- | --- |
| repository_id, file_id | Composite foreign key back to `repository_files` |
| symbol_name, symbol_type, parent_name | Name and type of the symbol. `parent_name` is the class, struct, or receiver. |
| language, code_content | Content is required |
| start_line, end_line | 1-based, end ≥ start |
| content_hash | Unique with file and line range, so unchanged chunks are not re-embedded |
| embedding | `vector(768)`, nullable until embedding succeeds |
| embedding_model | Model id that produced the vector |
| content_tsv | Stored generated `tsvector`, `simple` configuration, GIN index |

HNSW index: `embedding vector_cosine_ops`, `m = 16`, `ef_construction = 64`.

`768` matches `jina-embeddings-v2-base-code`. `EMBEDDING_DIMENSIONS` and this column must change together. The health check reports a mismatch.

Symbol types: `function`, `class`, `method`, `import`, `component`, `endpoint`, `query`, `config`, `declaration`, `text_chunk`. `parsed` means symbols are stored and embeddings are still empty. `ready` means every current chunk has a vector for `EMBEDDING_MODEL`.

### chat_sessions and chat_messages

A session belongs to one repository. Messages store `user`, `assistant`, or `system`, plus a `citations` JSONB array. A citation contains `file_path`, `symbol_name`, `start_line`, `end_line`, and `language`.

## API

| Method | Path | Phase |
| --- | --- | --- |
| GET | `/api/health` | 1 |
| POST | `/api/repositories/connect` | 2 |
| GET | `/api/repositories` | 2 |
| GET | `/api/repositories/{repo_id}` | 2 |
| GET | `/api/repositories/{repo_id}/status` | 2 |
| POST | `/api/repositories/{repo_id}/index` | 2, extended in 3 and 4 |
| POST | `/api/repositories/{repo_id}/reindex` | 4 |
| GET | `/api/repositories/{repo_id}/files` | 2 |
| GET | `/api/repositories/{repo_id}/file` | 2 |
| GET | `/api/repositories/{repo_id}/languages` | 2 |
| GET | `/api/repositories/{repo_id}/chunks` | 3 |
| POST | `/api/repositories/{repo_id}/search` | 5 |
| POST | `/api/chat` | 6 |
| GET | `/api/chat/history` | 6 |
| DELETE | `/api/chat/history` | 6 |
| DELETE | `/api/chat/history/{session_id}` | 6 |
| GET | `/api/stats` | 1 |

Responses use Pydantic models. Unexpected failures return `{ "error": { "code", "message" } }` without stack traces or database URLs. `/api/health` returns 200 when PostgreSQL, pgvector, the schema, and the embedding dimension all match, and 503 otherwise. The body still describes which check failed.

## Security boundaries

- Accept only HTTPS GitHub repository URLs. Clone with Git, not by fetching an archive and extracting it into an arbitrary path.
- Keep clones under `workspace/repos`. Delete or replace the directory on re-index.
- Skip `.env`, key files, and known secret names before they can be chunked or sent to a model.
- Cap file size. Skip binaries.
- Do not import, eval, or subprocess the repository.
- Do not write back to the clone except to delete it.
- Keep `GEMINI_API_KEY`, `JINA_API_KEY`, and `GITHUB_TOKEN` in `.env`.
- Rate-limit `POST /api/chat` and the connect, index, and search routes. The health route is unmetered.
- Treat file contents as data inside the prompt, delimited from the system instructions.

## Configuration

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Async SQLAlchemy URL. Local default uses host port 5433. |
| `BACKEND_HOST`, `BACKEND_PORT` | API bind address. Local default is `127.0.0.1:8010`. |
| `CORS_ORIGINS` | Browser origins allowed to call the API directly. |
| `JINA_API_KEY` | Optional. When set, embeddings use the Jina API. When empty, the same model runs locally. |
| `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS` | Provider switch. Default model `jina-embeddings-v2-base-code`, 768 dimensions. |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Answer generation. An empty key quotes retrieved source instead of calling Gemini. |
| `RETRIEVAL_MIN_SIMILARITY` | A chunk with no keyword match is kept only when its cosine similarity is at least this value. |
| `CLONE_WORKSPACE_DIR`, `MAX_FILE_SIZE_BYTES` | Ingestion limits, Phase 2. |
| `CHUNK_LINE_LIMIT`, `CHUNK_OVERLAP_LINES` | Split a symbol longer than the line limit. Default 120 lines with 15 lines of overlap. |
| `GITHUB_TOKEN` | Unused until private repositories are added. |
| `RETRIEVAL_SEMANTIC_WEIGHT`, `RETRIEVAL_KEYWORD_WEIGHT` | Hybrid score weights. Defaults are 0.7 and 0.3. |
| `RERANK_ENABLED`, `RERANK_MODEL` | Optional cross-encoder over the fused candidates. Default model `jinaai/jina-reranker-v1-tiny-en`. |

Ports 5432 and 8000 are left alone because other local projects already bind them.

## Folder structure

```text
codemind-ai/
  frontend/src/
    components/  pages/  layouts/
    services/    hooks/   types/
  backend/app/
    api/  core/  models/  schemas/  database/
    ingestion/  parsing/  chunking/  embeddings/
    retrieval/  rag/  evaluation/  services/  main.py
  backend/tests/
  docs/
  docker-compose.yml
  .env.example
```

`parsing`, `chunking`, `embeddings`, `retrieval`, and `rag` implement Phases 3–6.

## Dependencies

Phase 1 runtime:

- Python 3.12, FastAPI, Uvicorn, Pydantic Settings, SQLAlchemy 2, asyncpg, psycopg, pgvector, Alembic
- PostgreSQL 16 image `pgvector/pgvector:pg16`
- Node, React 19, TypeScript, Vite, Tailwind CSS, React Router, Lucide

Installed for parsing:

- Tree-sitter and grammars for Python, JavaScript, TypeScript, JSX, TSX, Java, C, C++, Go, Rust, SQL, HTML, CSS, JSON, and YAML
- Python's standard `ast` for Python files

Installed for embeddings:

- Jina embeddings HTTP client for `jina-embeddings-v2-base-code` (768 dimensions)
- FastEmbed local runtime of `jinaai/jina-embeddings-v2-base-code` when `JINA_API_KEY` is empty

Installed for retrieval:

- Hybrid search over `embedding` and `content_tsv`
- FastEmbed cross-encoder `jinaai/jina-reranker-v1-tiny-en` when `RERANK_ENABLED` is true

Installed for answers:

- Gemini `generateContent` client when `GEMINI_API_KEY` is set
- A source-quoting answer when the key is empty, using the same retrieved chunks

Installed for the workspace:

- Monaco Editor, read-only, opened from a citation or a file in the explorer

## Roadmap

| Phase | Delivers | Done when |
| --- | --- | --- |
| 1 | Monorepo, Postgres + pgvector, schema, health API, status UI | Health returns 200 and the UI shows the same checks |
| 2 | URL validation, clone, filter, structure summary, repository metadata | A public repo is stored with status `analyzed` |
| 3 | Tree-sitter, Python AST, symbols, structure-aware chunks with line numbers | Chunks for a sample repo reference real symbols and lines. Done. |
| 4 | Batch embeddings, vector storage, incremental re-index | Unchanged chunks are not re-embedded; dimension mismatches fail the health check. Done. |
| 5 | Semantic search, keyword search, hybrid rank, optional rerank | A known function name and a paraphrased question both return the right chunk. Done. |
| 6 | Gemini answers for explain, search, and debug, with citations | Answers quote retrieved files and refuse unsupported claims. Done. |
| 7 | Explorer, chat, Monaco navigation from citations, history | Clicking a citation opens the file at the cited lines. Done. |
| 8 | Unit and integration tests, retrieval evaluation, full Compose stack, deployment notes | The documented commands reproduce a healthy stack. Done. |

Phase 8 adds a fixed retrieval evaluation, the Compose `stack` profile, and [deployment notes](DEPLOYMENT.md). `docker compose up -d` still starts only PostgreSQL. `docker compose --profile stack up -d --build` also builds the API and the UI. The evaluation command checks four labeled questions and removes its temporary repository.
