from app.ingestion.structure import IndexedPath, analyze_structure


def test_analyze_structure_finds_layout_entry_points_and_api_files() -> None:
    files = [
        IndexedPath("frontend/src/App.tsx", "tsx"),
        IndexedPath("frontend/package.json", "json"),
        IndexedPath("backend/app/main.py", "python"),
        IndexedPath("backend/app/api/routes.py", "python"),
        IndexedPath("backend/migrations/001_init.sql", "sql"),
        IndexedPath("README.md", "markdown"),
    ]

    report = analyze_structure(files)

    assert report["file_count"] == 6
    assert report["language_distribution"]["python"] == 2
    assert report["configuration_files"] == ["frontend/package.json"]
    assert report["entry_points"] == ["backend/app/main.py", "frontend/src/App.tsx"]
    assert report["frontend_directories"] == ["frontend"]
    assert report["backend_directories"] == ["backend", "backend/app/api"]
    assert report["database_files"] == ["backend/migrations/001_init.sql"]
    assert report["api_files"] == ["backend/app/api/routes.py"]
    assert report["folder_tree"][0]["path"] == "backend"
    assert report["folder_tree"][-1]["name"] == "README.md"
