"""Select source files and reject secrets, binaries, and generated output."""

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

SKIP_DIRECTORIES = frozenset(
    {
        "node_modules",
        ".git",
        "dist",
        "build",
        "venv",
        ".venv",
        "__pycache__",
        ".next",
        "coverage",
        "htmlcov",
        "target",
        ".tox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
    }
)

LANGUAGE_BY_EXTENSION = {
    ".py": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "jsx",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".java": "java",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".hh": "cpp",
    ".c": "c",
    ".h": "c",
    ".go": "go",
    ".rs": "rust",
    ".sql": "sql",
    ".html": "html",
    ".htm": "html",
    ".css": "css",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".md": "markdown",
    ".markdown": "markdown",
}

TEXT_EXTENSIONS = frozenset(
    {
        ".txt",
        ".toml",
        ".ini",
        ".cfg",
        ".conf",
        ".xml",
        ".svg",
        ".sh",
        ".bash",
        ".zsh",
        ".lock",
        ".gradle",
        ".properties",
        ".env.example",
    }
)

TEXT_FILENAMES = frozenset(
    {
        "dockerfile",
        "makefile",
        "gemfile",
        "rakefile",
        "license",
        "licence",
        "copying",
        "notice",
        "authors",
        "changelog",
        "contributing",
        ".gitignore",
        ".gitattributes",
        ".editorconfig",
        ".nvmrc",
        ".python-version",
        ".env.example",
        ".env.sample",
        ".env.template",
    }
)

BINARY_EXTENSIONS = frozenset(
    {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".ico",
        ".pdf",
        ".zip",
        ".gz",
        ".tgz",
        ".tar",
        ".rar",
        ".7z",
        ".woff",
        ".woff2",
        ".ttf",
        ".eot",
        ".mp3",
        ".mp4",
        ".mov",
        ".avi",
        ".sqlite",
        ".db",
        ".wasm",
        ".jar",
        ".war",
        ".class",
        ".o",
        ".obj",
        ".a",
        ".so",
        ".dylib",
        ".dll",
        ".exe",
        ".pyc",
        ".pyo",
    }
)

GENERATED_SUFFIXES = (
    ".min.js",
    ".min.css",
    ".bundle.js",
    ".map",
)

SECRET_NAMES = frozenset(
    {
        ".env",
        ".npmrc",
        ".pypirc",
        ".netrc",
        "id_rsa",
        "id_dsa",
        "id_ecdsa",
        "id_ed25519",
        "credentials.json",
        "secrets.json",
        "service-account.json",
    }
)

SECRET_EXTENSIONS = frozenset({".pem", ".key", ".p12", ".pfx", ".keystore", ".kdbx"})
ALLOWED_ENV_NAMES = frozenset({".env.example", ".env.sample", ".env.template"})


@dataclass(frozen=True)
class ScannedFile:
    relative_path: str
    language: str
    file_hash: str
    file_size: int
    total_lines: int


@dataclass
class ScanResult:
    files: list[ScannedFile] = field(default_factory=list)
    skipped: dict[str, int] = field(default_factory=dict)

    def skip(self, reason: str) -> None:
        self.skipped[reason] = self.skipped.get(reason, 0) + 1


def scan_repository(root: Path, *, max_file_size_bytes: int, max_files: int) -> ScanResult:
    result = ScanResult()
    base = root.resolve()
    for dirpath, dirnames, filenames in os_walk(base):
        current = Path(dirpath)
        dirnames[:] = [
            name
            for name in dirnames
            if name.lower() not in SKIP_DIRECTORIES and not (current / name).is_symlink()
        ]
        for filename in filenames:
            path = current / filename
            consider_file(
                result,
                base,
                path,
                max_file_size_bytes=max_file_size_bytes,
                max_files=max_files,
            )
    result.files.sort(key=lambda item: item.relative_path)
    return result


def consider_file(
    result: ScanResult,
    root: Path,
    path: Path,
    *,
    max_file_size_bytes: int,
    max_files: int,
) -> None:
    if path.is_symlink():
        result.skip("symlink")
        return
    try:
        relative = path.resolve().relative_to(root)
    except ValueError:
        result.skip("symlink")
        return
    relative_path = relative.as_posix()
    if not relative_path or ".." in relative.parts:
        result.skip("symlink")
        return

    if is_secret(path):
        result.skip("secret")
        return
    lowered_name = path.name.lower()
    if lowered_name.endswith(GENERATED_SUFFIXES) or lowered_name == ".ds_store":
        result.skip("generated")
        return
    if path.suffix.lower() in BINARY_EXTENSIONS:
        result.skip("binary")
        return

    try:
        size = path.stat().st_size
    except OSError:
        result.skip("binary")
        return
    if size > max_file_size_bytes:
        result.skip("size")
        return

    language = detect_language(path)
    if language is None:
        result.skip("unsupported")
        return
    if len(result.files) >= max_files:
        result.skip("limit")
        return

    try:
        payload = path.read_bytes()
    except OSError:
        result.skip("binary")
        return
    if b"\0" in payload:
        result.skip("binary")
        return

    text = payload.decode("utf-8", errors="replace")
    line_count = text.count("\n") + (0 if text.endswith("\n") or text == "" else 1)
    result.files.append(
        ScannedFile(
            relative_path=relative_path,
            language=language,
            file_hash=hashlib.sha256(payload).hexdigest(),
            file_size=size,
            total_lines=line_count,
        )
    )


def detect_language(path: Path) -> str | None:
    extension = path.suffix.lower()
    if extension in LANGUAGE_BY_EXTENSION:
        return LANGUAGE_BY_EXTENSION[extension]
    name = path.name.lower()
    if name.startswith("readme"):
        return "markdown"
    if name in TEXT_FILENAMES or extension in TEXT_EXTENSIONS:
        return "other"
    if extension == "" and name not in TEXT_FILENAMES:
        return None
    return None


def is_secret(path: Path) -> bool:
    name = path.name.lower()
    if name in ALLOWED_ENV_NAMES:
        return False
    if name in SECRET_NAMES or name.startswith(".env."):
        return True
    return path.suffix.lower() in SECRET_EXTENSIONS


def os_walk(root: Path):
    import os

    return os.walk(root, followlinks=False)
