from pathlib import Path

from app.ingestion.filter import scan_repository


def test_scan_keeps_source_and_drops_secrets_binaries_and_dependencies(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    (source / "app.py").write_text("def hello():\n    return 'ok'\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Demo\n", encoding="utf-8")
    (tmp_path / "README").write_text("plain readme\n", encoding="utf-8")
    (tmp_path / "LICENSE").write_text("MIT\n", encoding="utf-8")
    (tmp_path / ".env").write_text("API_KEY=secret\n", encoding="utf-8")
    (tmp_path / ".env.example").write_text("API_KEY=\n", encoding="utf-8")
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    modules = tmp_path / "node_modules" / "leftpad"
    modules.mkdir(parents=True)
    (modules / "index.js").write_text("module.exports = 1\n", encoding="utf-8")
    generated = tmp_path / "app.min.js"
    generated.write_text("function a(){return 1}\n", encoding="utf-8")
    (tmp_path / "notes.toml").write_text("name = 'demo'\n", encoding="utf-8")
    huge = tmp_path / "huge.py"
    huge.write_text("x = 1\n" * 50, encoding="utf-8")

    result = scan_repository(tmp_path, max_file_size_bytes=32, max_files=10)
    paths = [item.relative_path for item in result.files]

    assert "src/app.py" in paths
    assert "README.md" in paths
    assert "README" in paths
    assert "LICENSE" in paths
    assert ".env.example" in paths
    assert "notes.toml" in paths
    assert ".env" not in paths
    assert "logo.png" not in paths
    assert "node_modules/leftpad/index.js" not in paths
    assert "app.min.js" not in paths
    assert "huge.py" not in paths
    assert result.skipped["secret"] == 1
    assert result.skipped["binary"] == 1
    assert result.skipped["generated"] == 1
    assert result.skipped["size"] == 1

    readme = next(item for item in result.files if item.relative_path == "README")
    assert readme.language == "markdown"
    python = next(item for item in result.files if item.relative_path == "src/app.py")
    assert python.language == "python"
    assert python.total_lines == 2
    assert len(python.file_hash) == 64
