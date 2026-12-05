import pytest

from app.ingestion.github_url import GitHubURLError, parse_github_url


def test_parse_accepts_a_repository_root() -> None:
    parsed = parse_github_url("https://github.com/octocat/Hello-World")
    assert parsed.owner == "octocat"
    assert parsed.name == "Hello-World"
    assert parsed.canonical_url == "https://github.com/octocat/Hello-World"


def test_parse_strips_git_suffix_and_trailing_slash() -> None:
    parsed = parse_github_url("https://github.com/octocat/Hello-World.git/")
    assert parsed.canonical_url == "https://github.com/octocat/Hello-World"


@pytest.mark.parametrize(
    "value",
    [
        "http://github.com/octocat/Hello-World",
        "git@github.com:octocat/Hello-World.git",
        "https://gitlab.com/octocat/Hello-World",
        "https://github.com/octocat/Hello-World/tree/main",
        "https://user:token@github.com/octocat/Hello-World",
        "https://github.com/octocat/Hello-World?tab=readme",
        "file:///tmp/repo",
        "https://github.com/../secret",
        "",
    ],
)
def test_parse_rejects_urls_that_are_not_a_public_repository(value: str) -> None:
    with pytest.raises(GitHubURLError):
        parse_github_url(value)
