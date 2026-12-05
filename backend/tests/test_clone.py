from pathlib import Path

import pytest

from app.ingestion.clone import CloneError, clone_repository


def test_clone_refuses_a_destination_outside_the_workspace(tmp_path: Path) -> None:
    with pytest.raises(CloneError, match="outside the workspace"):
        clone_repository(
            "https://github.com/octocat/Hello-World",
            tmp_path.parent / "elsewhere",
            5,
            tmp_path,
        )


def test_clone_public_hello_world(tmp_path: Path) -> None:
    result = clone_repository(
        "https://github.com/octocat/Hello-World",
        tmp_path / "Hello-World",
        60,
        tmp_path,
    )
    assert len(result.commit_hash) >= 7
    assert result.branch
    assert (tmp_path / "Hello-World" / "README").is_file()
