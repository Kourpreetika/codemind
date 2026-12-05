# Development progress

## Phase 1 — Project foundation

Status: complete.

FastAPI, the React shell, PostgreSQL 16, and pgvector are running. `GET /api/health` checks the database, the vector extension, the schema, and the embedding dimension.

## Phase 2 — GitHub repository ingestion

Status: complete.

### Delivered

- Public GitHub URL validation. Other hosts, credentials, file URLs, and non-repository paths are rejected.
- Shallow Git clone into `workspace/repos/{id}`. The clone does not execute repository code.
- File filtering for dependency directories, binaries, generated files, secrets, symlinks, and the size limit.
- Language detection for the supported extensions, plus plain documentation files such as `README` and `LICENSE`.
- Repository, branch, commit hash, and file metadata stored in PostgreSQL.
- Unchanged files keep their hash on re-index. Changed files are updated. Removed files are deleted.
- Structure summary: folder tree, languages, configuration files, entry points, frontend and backend directories, API files, and database files.
- Status moves through `cloning` and `filtering` to `analyzed`. `analyzed` means the file snapshot is stored. Parsing has not run.
- Repository pages and dashboard counts read from the API.

### Verification

- Backend tests: 25 passed, including a clone of `https://github.com/octocat/Hello-World`.
- Frontend typecheck passed.
- The UI connected Hello-World, stored commit `7fd1a60`, and opened `README` with the text `Hello World!`.
- A GitLab URL was rejected with “Only github.com repositories are accepted.”
- The dashboard reported 1 repository, 1 indexed file, 0 chunks, and 0 questions.

## Phase 3 — Parsing and structure-aware chunks

Status: complete.

### Delivered

- Python files are parsed with the standard `ast` module. Decorated routes become `endpoint` chunks, class methods keep `parent_name`, imports and uppercase constants are stored, and SQL string literals become `query` chunks.
- JavaScript, TypeScript, JSX, TSX, Java, C, C++, Go, Rust, SQL, HTML, CSS, JSON, and YAML use Tree-sitter. JSX and TSX capitalized components are `component` chunks. Express-style `app.get` and `router.post` calls are `endpoint` chunks.
- Markdown is split on headings. A file the grammar cannot parse is split into text windows and the file's `parse_strategy` is `text_fallback`.
- A symbol longer than `CHUNK_LINE_LIMIT` (120 lines) is split into windows with `CHUNK_OVERLAP_LINES` (15) of overlap. Each piece keeps the original line numbers and source text.
- Parsing runs at the end of connect and re-index. Unchanged files keep their chunks. Changed files are parsed again. The repository status finishes at `parsed`. Embeddings stay null.
- `GET /api/repositories/{id}/chunks` returns the stored symbols. The repository page lists them and highlights the matching lines.

### Verification

- Backend tests: 33 passed. They cover Python AST symbols, JavaScript and TSX, Java, C++, Go, SQL, CSS, JSON, heading splits, oversized functions, text fallback for broken Python, and a database round trip that checks line numbers and a null embedding.
- Frontend typecheck passed.
- Re-indexing Hello-World finished at `parsed`. The README is one `text_fallback` chunk, lines 1–1, content `Hello World!`. The repository page shows that chunk, and the dashboard chunk count is 1.

## Phase 4 — Embeddings and vector storage

Status: complete.

### Delivered

- After parsing, chunks with a null vector, or a vector from a different model, are embedded in batches.
- With `JINA_API_KEY` set, the Jina API is called with `jina-embeddings-v2-base-code`, float output, normalization, and truncation. With the key empty, FastEmbed runs `jinaai/jina-embeddings-v2-base-code` on this machine. Each stored vector is rejected unless its length is 768.
- The vector and `embedding_model` are written on `code_chunks`. The repository status finishes at `ready`.
- A second pass does not embed chunks that already have a vector for the current model. Changing a file still replaces its chunks, and those new chunks are embedded.
- A rejected API key stops the repository at `failed` with a short message. The chunks remain. Health still fails when the `vector` column dimension does not match `EMBEDDING_DIMENSIONS`.

### Verification

- Backend tests: 38 passed. They cover the Jina request body, index ordering, a wrong dimension, the local-model path when the key is empty, storing a 768-dimension vector, and skipping that chunk on the next run.
- Frontend typecheck passed.
- `JINA_API_KEY` is empty. Hello-World was embedded locally. Status is `ready`, the README chunk has a 768-dimension vector for `jina-embeddings-v2-base-code`, and the dashboard embedded count is 1.

## Phase 5 — Hybrid retrieval

Status: complete.

### Delivered

- `POST /api/repositories/{id}/search` embeds the query with the same model used for the code, then runs cosine search and full-text search.
- Scores are normalized per side. A chunk missing from one side scores 0 there. The combined score is `0.7 * semantic + 0.3 * keyword`.
- With `RERANK_ENABLED`, the fused shortlist is reordered by `jinaai/jina-reranker-v1-tiny-en`. The response still includes the hybrid scores, the path, the symbol, and the line range.
- A repository that is not `ready` returns 409. The route does not call Gemini.

### Verification

- Backend tests: 44 passed. They cover weight fusion, a function-name query, a paraphrase with no shared words, a reranker that changes the order, and the HTTP status codes.
- The Search page lists ready repositories and shows the returned chunks.
- Hello-World is ready. Searching `Hello` and `a short greeting` both return the README chunk, lines 1–1. The greeting query has keyword score 0 and is carried by the vector score.

## Phase 6 — Grounded answers

Status: complete.

### Delivered

- `POST /api/chat` classifies a question as explanation, search, or debugging, then uses the Phase 5 retriever.
- A chunk with no keyword match is used only when its raw cosine similarity is at least `RETRIEVAL_MIN_SIMILARITY`. If nothing qualifies, the answer is that the indexed context is insufficient, and no model is called.
- With `GEMINI_API_KEY` set, Gemini receives the project system prompt and the retrieved source as data. With the key empty, the answer quotes that source, including the path and line range.
- The user question, the answer, and the citations are stored on a chat session. `GET /api/chat/history` returns them. The Chat page shows the answer, the citations, and earlier questions.

### Verification

- Backend tests: 49 passed. They cover classification, the Gemini request body, a rejected key, a weak question that does not call the model, and an answer that quotes `README` lines 1–1.
- Hello-World is ready and `GEMINI_API_KEY` is empty. “What does the README say?” quotes `Hello World!` and cites `README` lines 1–1. “How does the payment retry work?” returns the insufficient-context answer with no citations.

## Phase 7 — Workspace and source navigation

Status: complete.

### Delivered

- The Chat page shows the file tree, the answer, and a read-only Monaco editor.
- A citation opens the indexed file and highlights the cited line range.
- A history entry restores that question, answer, and citations.
- The repository file view uses the same read-only editor. Nothing is written back to the clone.

### Verification

- Frontend typecheck passed.
- In the browser, opening the Hello-World README citation shows `Hello World!` on line 1 in the editor.

## Phase 8 — Tests and deployment

Status: complete.

### Delivered

- `python -m app.evaluation` scores a fixed set: `load_users`, `save_order`, the paraphrase `retrieve account records`, and an unsupported payment question. A miss exits nonzero. The temporary repository is deleted.
- `docker compose up -d` still starts only PostgreSQL. `docker compose --profile stack up -d --build` also builds the API and an nginx UI that proxies `/api`.
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) records the local commands, the stack profile, the health check, and the ports.

### Verification

- Backend tests include the gold evaluation and the earlier ingestion, parsing, embedding, retrieval, and chat tests.
- `python -m app.evaluation` prints `retrieval evaluation 4/4`.
- The stack profile built. With `API_PORT=8012` and `WEB_PORT=8090`, `http://127.0.0.1:8012/api/health` and `http://127.0.0.1:8090/api/health` both returned status ok, version 0.8.0, phase 8. The UI itself returned HTTP 200. Port 8088 was already in use, so the check used 8090.

## Phase status

| Phase | Status |
| --- | --- |
| 1. Foundation, database, and health | Complete |
| 2. GitHub ingestion | Complete |
| 3. Parsing and structure-aware chunks | Complete |
| 4. Embeddings and vector storage | Complete |
| 5. Hybrid retrieval | Complete |
| 6. Gemini assistant and citations | Complete |
| 7. Monaco workspace and chat history | Complete |
| 8. Evaluation, tests, and deployment | Complete |
