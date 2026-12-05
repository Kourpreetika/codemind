from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ConnectRepositoryRequest(BaseModel):
    github_url: str = Field(min_length=1, max_length=300)


class RepositorySummary(BaseModel):
    id: int
    name: str
    owner: str
    github_url: str
    branch: str
    commit_hash: str | None
    indexing_status: str
    error_message: str | None
    file_count: int
    created_at: datetime
    updated_at: datetime
    last_indexed_at: datetime | None


class RepositoryListResponse(BaseModel):
    items: list[RepositorySummary]


class TreeNode(BaseModel):
    name: str
    path: str
    type: Literal["directory", "file"]
    children: list["TreeNode"] = Field(default_factory=list)


class StructureReport(BaseModel):
    file_count: int
    language_distribution: dict[str, int]
    configuration_files: list[str]
    entry_points: list[str]
    frontend_directories: list[str]
    backend_directories: list[str]
    database_files: list[str]
    api_files: list[str]
    folder_tree: list[TreeNode]


class RepositoryDetail(RepositorySummary):
    skipped: dict[str, int]
    chunk_count: int
    embedded_count: int
    structure: StructureReport


class RepositoryStatus(BaseModel):
    id: int
    indexing_status: str
    error_message: str | None
    branch: str
    commit_hash: str | None
    file_count: int
    skipped: dict[str, int]
    updated_at: datetime
    last_indexed_at: datetime | None


class FileSummary(BaseModel):
    id: int
    file_path: str
    language: str
    file_size: int
    total_lines: int
    parse_strategy: str


class FileListResponse(BaseModel):
    items: list[FileSummary]
    total: int
    limit: int
    offset: int


class FileContentResponse(BaseModel):
    file_path: str
    language: str
    total_lines: int
    parse_strategy: str
    content: str


class ChunkSummary(BaseModel):
    id: int
    file_path: str
    symbol_name: str | None
    symbol_type: str
    parent_name: str | None
    language: str
    start_line: int
    end_line: int
    embedded: bool
    code_content: str


class ChunkListResponse(BaseModel):
    items: list[ChunkSummary]
    total: int


class LanguageCount(BaseModel):
    language: str
    file_count: int


class LanguageListResponse(BaseModel):
    items: list[LanguageCount]


class StatsResponse(BaseModel):
    repositories: int
    files: int
    chunks: int
    embedded: int
    questions: int
    languages: list[str]
    recent_repositories: list[RepositorySummary]
