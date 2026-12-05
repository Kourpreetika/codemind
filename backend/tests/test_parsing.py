import shutil
import uuid

from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, func, select

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.main import app
from app.models import CodeChunk, Repository, RepositoryFile
from app.parsing.service import parse_source
from app.parsing.store import parse_pending_files

PYTHON_SOURCE = """from fastapi import FastAPI
app = FastAPI()

MAX_RETRIES = 3

@app.get("/health")
def health():
    return {"ok": True}

class User:
    MAX_AGE = 120

    def name(self):
        return "a"

def load():
    query = \"\"\"
    SELECT id FROM users WHERE active = 1
    \"\"\"
    return query
"""

JAVASCRIPT_SOURCE = """import express from "express";

export function hello() {
  return 1;
}

class Box {
  method() {
    return 2;
  }
}

const load = function () {
  return 3;
};

app.get("/pay", login);
"""


def test_python_ast_extracts_functions_classes_routes_and_sql() -> None:
    result = parse_source("app.py", "python", PYTHON_SOURCE)
    assert result.strategy == "python_ast"
    _assert_slices_match_source(PYTHON_SOURCE, result.chunks)
    assert _names(result, "import") == ["fastapi"]
    assert _names(result, "config") == ["MAX_AGE", "MAX_RETRIES"]
    assert _names(result, "endpoint") == ["/health"]
    assert _names(result, "class") == ["User"]
    assert _names(result, "method") == ["name"]
    assert _names(result, "function") == ["load"]
    assert any(chunk.symbol_type == "query" and "SELECT id FROM users" in chunk.code_content for chunk in result.chunks)
    method = next(chunk for chunk in result.chunks if chunk.symbol_type == "method")
    assert method.parent_name == "User"
    endpoint = next(chunk for chunk in result.chunks if chunk.symbol_type == "endpoint")
    assert endpoint.start_line == PYTHON_SOURCE.splitlines().index('@app.get("/health")') + 1
    assert "def health" in endpoint.code_content


def test_javascript_tree_sitter_extracts_routes_and_jsx_components() -> None:
    result = parse_source("server.js", "javascript", JAVASCRIPT_SOURCE)
    assert result.strategy == "tree_sitter"
    _assert_slices_match_source(JAVASCRIPT_SOURCE, result.chunks)
    assert any(name and "express" in name for name in _names(result, "import"))
    assert _names(result, "function") == ["hello", "load"]
    assert _names(result, "class") == ["Box"]
    assert _names(result, "method") == ["method"]
    assert _names(result, "endpoint") == ["/pay"]
    assert next(chunk for chunk in result.chunks if chunk.symbol_type == "method").parent_name == "Box"

    component = parse_source("Login.tsx", "tsx", "export const Login = () => <button>Go</button>;\n")
    assert component.strategy == "tree_sitter"
    assert _names(component, "component") == ["Login"]


def test_broken_python_is_labeled_text_fallback() -> None:
    result = parse_source("broken.py", "python", "def (\n")
    assert result.strategy == "text_fallback"
    assert result.chunks
    assert result.chunks[0].symbol_type == "text_chunk"
    _assert_slices_match_source("def (\n", result.chunks)


def test_markdown_splits_on_headings() -> None:
    source = "# Title\n\nhello\n\n## Next\n\nworld\n"
    result = parse_source("README.md", "markdown", source)
    assert result.strategy == "text_fallback"
    assert [chunk.symbol_name for chunk in result.chunks] == ["Title", "Next"]
    assert "hello" in result.chunks[0].code_content
    assert "world" in result.chunks[1].code_content
    _assert_slices_match_source(source, result.chunks)


def test_oversized_function_is_split_without_rewriting_lines() -> None:
    lines = ["def big():"] + [f"    value = {index}" for index in range(200)]
    source = "\n".join(lines) + "\n"
    result = parse_source("big.py", "python", source, line_limit=40, overlap=5)
    assert result.strategy == "python_ast"
    assert len(result.chunks) > 1
    assert result.chunks[0].start_line == 1
    assert result.chunks[-1].end_line == len(lines)
    assert result.chunks[1].start_line < result.chunks[0].end_line
    assert all("(part " in (chunk.symbol_name or "") for chunk in result.chunks)
    _assert_slices_match_source(source, result.chunks)


def test_tree_sitter_languages_keep_real_line_numbers() -> None:
    java = parse_source(
        "User.java",
        "java",
        "import java.util.List;\npublic class User {\n  public String name() { return \"a\"; }\n}\n",
    )
    assert java.strategy == "tree_sitter"
    assert _names(java, "class") == ["User"]
    assert _names(java, "method") == ["name"]
    assert next(chunk for chunk in java.chunks if chunk.symbol_type == "method").parent_name == "User"

    cpp = parse_source(
        "user.cpp",
        "cpp",
        "class User {\npublic:\n  int name() { return 1; }\n};\nint hello() { return 1; }\n",
    )
    assert _names(cpp, "class") == ["User"]
    assert "name" in _names(cpp, "method")
    assert _names(cpp, "function") == ["hello"]

    go = parse_source("user.go", "go", 'package main\nfunc (u *User) name() string { return "a" }\n')
    assert _names(go, "method") == ["name"]
    assert go.chunks[0].parent_name == "User"

    sql = parse_source("schema.sql", "sql", "SELECT id FROM users;\nCREATE TABLE accounts (id INT);\n")
    assert sql.strategy == "tree_sitter"
    assert len([chunk for chunk in sql.chunks if chunk.symbol_type == "query"]) == 2

    css = parse_source("app.css", "css", "body { color: red; }\n.login { display: flex; }\n")
    assert _names(css, "declaration") == [".login", "body"]

    config = parse_source("app.json", "json", '{"name": "codemind"}\n')
    assert config.strategy == "tree_sitter"
    assert _names(config, "config") == ["document"]


def test_blank_file_is_skipped() -> None:
    result = parse_source("empty.py", "python", "\n\n")
    assert result.strategy == "skipped"
    assert result.chunks == []


async def test_parse_pending_files_stores_chunks_with_line_numbers() -> None:
    repository_id = await _insert_repository()
    workspace = get_settings().workspace_root / str(repository_id)
    source = "class User:\n    def name(self):\n        return \"a\"\n"
    try:
        workspace.mkdir(parents=True)
        (workspace / "app.py").write_text(source)
        async with SessionLocal() as session:
            session.add(
                RepositoryFile(
                    repository_id=repository_id,
                    file_path="app.py",
                    language="python",
                    file_hash="a" * 64,
                    file_size=len(source.encode()),
                    total_lines=3,
                    parse_strategy="pending",
                )
            )
            await session.commit()
        await parse_pending_files(repository_id, workspace)
        await parse_pending_files(repository_id, workspace)

        async with SessionLocal() as session:
            repository = await session.get(Repository, repository_id)
            assert repository is not None
            assert repository.indexing_status == "parsed"
            chunks = (
                await session.scalars(
                    select(CodeChunk)
                    .where(CodeChunk.repository_id == repository_id)
                    .order_by(CodeChunk.start_line, CodeChunk.symbol_type)
                )
            ).all()
            assert len(chunks) == 2
            assert all(chunk.embedding is None for chunk in chunks)
            method = next(chunk for chunk in chunks if chunk.symbol_type == "method")
            assert method.symbol_name == "name"
            assert method.parent_name == "User"
            assert method.start_line == 2
            assert method.code_content == "\n".join(source.splitlines()[method.start_line - 1 : method.end_line])
            stored = await session.scalar(
                select(RepositoryFile).where(RepositoryFile.repository_id == repository_id)
            )
            assert stored is not None
            assert stored.parse_strategy == "python_ast"
            count = await session.scalar(
                select(func.count()).select_from(CodeChunk).where(CodeChunk.repository_id == repository_id)
            )
            assert count == 2

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            listed = await client.get(
                f"/api/repositories/{repository_id}/chunks",
                params={"file_path": "app.py", "symbol_type": "method"},
            )
            assert listed.status_code == 200
            body = listed.json()
            assert body["total"] == 1
            assert body["items"][0]["parent_name"] == "User"
            assert body["items"][0]["start_line"] == 2
            detail = await client.get(f"/api/repositories/{repository_id}")
            assert detail.json()["chunk_count"] == 2
            assert detail.json()["indexing_status"] == "parsed"
    finally:
        shutil.rmtree(workspace, ignore_errors=True)
        await _delete_repository(repository_id)


def _names(result, symbol_type: str) -> list[str]:
    return sorted(chunk.symbol_name or "" for chunk in result.chunks if chunk.symbol_type == symbol_type)


def _assert_slices_match_source(source: str, chunks) -> None:
    lines = source.splitlines()
    assert chunks
    for chunk in chunks:
        assert chunk.code_content == "\n".join(lines[chunk.start_line - 1 : chunk.end_line])
        assert chunk.content_hash


async def _insert_repository() -> int:
    name = f"repo-{uuid.uuid4().hex[:8]}"
    async with SessionLocal() as session:
        repository = Repository(
            name=name,
            owner="codemind-phase3",
            github_url=f"https://github.com/codemind-phase3/{name}",
            branch="main",
            indexing_status="cloning",
        )
        session.add(repository)
        await session.commit()
        await session.refresh(repository)
        return repository.id


async def _delete_repository(repository_id: int) -> None:
    async with SessionLocal() as session:
        await session.execute(delete(Repository).where(Repository.id == repository_id))
        await session.commit()
