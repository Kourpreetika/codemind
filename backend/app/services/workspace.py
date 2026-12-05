"""Read indexed files from a clone without leaving the workspace."""

from pathlib import Path


class WorkspacePathError(Exception):
    """The requested path is not a safe relative file path."""


def read_workspace_file(workspace: Path, relative_path: str) -> str:
    relative = _safe_relative(relative_path)
    root = workspace.resolve()
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        raise FileNotFoundError(relative_path)
    return candidate.read_text(encoding="utf-8", errors="replace")


def _safe_relative(relative_path: str) -> Path:
    if not relative_path or relative_path.startswith(("/", "\\")):
        raise WorkspacePathError("Invalid file path.")
    path = Path(relative_path)
    if path.is_absolute() or ".." in path.parts or "\\" in relative_path:
        raise WorkspacePathError("Invalid file path.")
    return path
