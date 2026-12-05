"""Clone a public GitHub repository into the workspace."""

import logging
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

_COMMIT_CHARS = set("0123456789abcdef")


class CloneError(Exception):
    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class CloneResult:
    commit_hash: str
    branch: str


def clone_repository(
    canonical_url: str,
    destination: Path,
    timeout_seconds: int,
    workspace_root: Path,
) -> CloneResult:
    """Clone with Git. The repository is not executed."""
    root = workspace_root.resolve()
    target = destination.resolve()
    if not target.is_relative_to(root) or target == root:
        raise CloneError("Refusing to clone outside the workspace.")

    if target.exists():
        shutil.rmtree(target)
    target.parent.mkdir(parents=True, exist_ok=True)

    command = [
        "git",
        "-c",
        "credential.helper=",
        "-c",
        "protocol.file.allow=never",
        "clone",
        "--depth",
        "1",
        "--single-branch",
        "--no-tags",
        "--",
        canonical_url,
        str(target),
    ]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env=_git_env(),
            check=False,
        )
    except subprocess.TimeoutExpired:
        shutil.rmtree(target, ignore_errors=True)
        raise CloneError("Cloning timed out.") from None
    except FileNotFoundError:
        raise CloneError("Git is not installed on the server.") from None

    if completed.returncode != 0:
        shutil.rmtree(target, ignore_errors=True)
        logger.warning("git clone failed: %s", _tail(completed.stderr))
        raise CloneError(_public_clone_error(completed.stderr))

    commit_hash = _git(target, "rev-parse", "HEAD")
    if not commit_hash or any(character not in _COMMIT_CHARS for character in commit_hash):
        raise CloneError("The clone did not produce a commit hash.")
    branch = _branch_name(target)
    return CloneResult(commit_hash=commit_hash, branch=branch)


def _branch_name(destination: Path) -> str:
    branch = _git(destination, "rev-parse", "--abbrev-ref", "HEAD")
    if branch and branch != "HEAD" and "\n" not in branch:
        return branch
    remote = _git(destination, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if remote.startswith("origin/"):
        return remote.removeprefix("origin/")
    return "main"


def _git(destination: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(destination), *args],
        capture_output=True,
        text=True,
        timeout=30,
        env=_git_env(),
        check=False,
    )
    if completed.returncode != 0:
        raise CloneError("The clone completed, but its Git metadata could not be read.")
    return completed.stdout.strip()


def _git_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "Never"
    return env


def _public_clone_error(stderr: str) -> str:
    lowered = stderr.lower()
    if "not found" in lowered or "repository not found" in lowered:
        return "The repository was not found or is not public."
    if "authentication" in lowered or "permission denied" in lowered:
        return "The repository is not publicly accessible."
    if "could not resolve host" in lowered or "unable to access" in lowered:
        return "GitHub could not be reached."
    return "Cloning failed."


def _tail(value: str) -> str:
    compact = " ".join(value.split())
    return compact[-400:]
