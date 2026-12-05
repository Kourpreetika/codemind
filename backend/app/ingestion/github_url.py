"""Validate public GitHub repository URLs."""

from dataclasses import dataclass
from urllib.parse import urlparse
import re

_COMPONENT = re.compile(r"^[A-Za-z0-9_.-]+$")


class GitHubURLError(ValueError):
    """The value is not a public GitHub repository URL."""


@dataclass(frozen=True)
class GitHubRepositoryRef:
    owner: str
    name: str
    canonical_url: str


def parse_github_url(value: str) -> GitHubRepositoryRef:
    raw = value.strip()
    if not raw:
        raise GitHubURLError("Enter a GitHub repository URL.")
    if any(character in raw for character in ("\n", "\r", "\t", " ")):
        raise GitHubURLError("The URL cannot contain whitespace.")

    parsed = urlparse(raw)
    if parsed.scheme != "https":
        raise GitHubURLError("Use an https://github.com repository URL.")
    if parsed.username or parsed.password or "@" in (parsed.netloc or ""):
        raise GitHubURLError("Repository URLs must not include credentials.")
    if (parsed.hostname or "").lower() != "github.com":
        raise GitHubURLError("Only github.com repositories are accepted.")
    if parsed.query or parsed.fragment:
        raise GitHubURLError("Remove query parameters and fragments from the URL.")

    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) != 2:
        raise GitHubURLError(
            "Use the repository root, for example https://github.com/owner/name."
        )

    owner, name = parts
    if name.endswith(".git"):
        name = name[:-4]
    if not _valid_component(owner) or not _valid_component(name):
        raise GitHubURLError("The owner or repository name is not valid.")

    return GitHubRepositoryRef(
        owner=owner,
        name=name,
        canonical_url=f"https://github.com/{owner}/{name}",
    )


def _valid_component(value: str) -> bool:
    if not value or len(value) > 100:
        return False
    if value.startswith((".", "-")) or value.endswith((".", "-")):
        return False
    if ".." in value:
        return False
    return _COMPONENT.fullmatch(value) is not None
