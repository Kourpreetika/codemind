"""Read indexed files from a clone without leaving the workspace."""

from pathlib import Path

import httpx


class WorkspacePathError(Exception):
    """The requested path is not a safe relative file path."""


def read_workspace_file(workspace: Path, relative_path: str) -> str:
    relative = _safe_relative(relative_path)
    root = workspace.resolve()
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        raise FileNotFoundError(relative_path)
    return candidate.read_text(encoding="utf-8", errors="replace")


async def fetch_github_file(owner: str, name: str, ref: str, relative_path: str) -> str:
    """Read a public file when the clone is not on this machine."""
    _safe_relative(relative_path)
    url = f"https://raw.githubusercontent.com/{owner}/{name}/{ref}/{relative_path}"
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        response = await client.get(url)
    if response.status_code != 200:
        raise FileNotFoundError(relative_path)
    return response.text


def _safe_relative(relative_path: str) -> Path:
    if not relative_path or relative_path.startswith(("/", "\\")):
        raise WorkspacePathError("Invalid file path.")
    path = Path(relative_path)
    if path.is_absolute() or ".." in path.parts or "\\" in relative_path:
        raise WorkspacePathError("Invalid file path.")
    return path
