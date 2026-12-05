"""Describe a filtered repository from its indexed paths."""

from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class IndexedPath:
    path: str
    language: str


CONFIG_NAMES = frozenset(
    {
        "package.json",
        "pyproject.toml",
        "requirements.txt",
        "setup.py",
        "setup.cfg",
        "go.mod",
        "cargo.toml",
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "settings.gradle",
        "tsconfig.json",
        "jsconfig.json",
        "vite.config.ts",
        "vite.config.js",
        "next.config.js",
        "next.config.ts",
        "docker-compose.yml",
        "docker-compose.yaml",
        "dockerfile",
        "alembic.ini",
        "composer.json",
        "gemfile",
        ".gitignore",
    }
)

ENTRY_NAMES = frozenset(
    {
        "main.py",
        "app.py",
        "manage.py",
        "wsgi.py",
        "asgi.py",
        "main.go",
        "main.rs",
        "lib.rs",
        "index.js",
        "index.ts",
        "index.jsx",
        "index.tsx",
        "main.tsx",
        "main.jsx",
        "app.tsx",
        "app.jsx",
        "server.js",
        "server.ts",
        "main.java",
    }
)

FRONTEND_DIRECTORIES = frozenset({"frontend", "client", "web", "ui"})
BACKEND_DIRECTORIES = frozenset({"backend", "server", "api"})
API_DIRECTORIES = frozenset({"api", "routes", "routers", "controllers", "endpoints"})
DATABASE_DIRECTORIES = frozenset({"migrations", "migration", "alembic", "prisma", "db"})


def analyze_structure(files: list[IndexedPath]) -> dict:
    paths = [item.path for item in files]
    counts = Counter(item.language for item in files)
    return {
        "file_count": len(files),
        "language_distribution": dict(sorted(counts.items(), key=lambda item: (-item[1], item[0]))),
        "configuration_files": _matching_names(paths, CONFIG_NAMES),
        "entry_points": _matching_names(paths, ENTRY_NAMES),
        "frontend_directories": _directory_hits(paths, FRONTEND_DIRECTORIES),
        "backend_directories": _directory_hits(paths, BACKEND_DIRECTORIES),
        "database_files": _database_files(files),
        "api_files": _api_files(paths),
        "folder_tree": build_tree(paths),
    }


def build_tree(paths: list[str]) -> list[dict]:
    root: dict = {}
    for path in paths:
        node = root
        parts = path.split("/")
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        files = node.setdefault("__files__", [])
        files.append(parts[-1])
    return _serialize(root, "")


def _serialize(node: dict, prefix: str) -> list[dict]:
    entries: list[dict] = []
    for name in sorted(key for key in node if key != "__files__"):
        path = f"{prefix}{name}"
        entries.append(
            {
                "name": name,
                "path": path,
                "type": "directory",
                "children": _serialize(node[name], f"{path}/"),
            }
        )
    for name in sorted(node.get("__files__", [])):
        path = f"{prefix}{name}"
        entries.append({"name": name, "path": path, "type": "file"})
    return entries


def _matching_names(paths: list[str], names: frozenset[str]) -> list[str]:
    return sorted(path for path in paths if path.rsplit("/", 1)[-1].lower() in names)


def _directory_hits(paths: list[str], markers: frozenset[str]) -> list[str]:
    found: set[str] = set()
    for path in paths:
        parts = path.split("/")
        for index, part in enumerate(parts[:-1]):
            if part.lower() in markers:
                found.add("/".join(parts[: index + 1]))
    return sorted(found)


def _database_files(files: list[IndexedPath]) -> list[str]:
    matches: list[str] = []
    for item in files:
        parts = {part.lower() for part in item.path.split("/")}
        name = item.path.rsplit("/", 1)[-1].lower()
        if item.language == "sql" or name in {"schema.prisma", "schema.sql"}:
            matches.append(item.path)
            continue
        if parts & DATABASE_DIRECTORIES:
            matches.append(item.path)
    return sorted(matches)


def _api_files(paths: list[str]) -> list[str]:
    matches: list[str] = []
    for path in paths:
        parts = [part.lower() for part in path.split("/")]
        name = parts[-1]
        directories = set(parts[:-1])
        if directories & API_DIRECTORIES or name.startswith(("route", "router", "endpoint")):
            matches.append(path)
    return sorted(matches)
