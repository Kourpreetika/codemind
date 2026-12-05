from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import DEFAULT_EMBEDDING_DIMENSIONS
from app.database.base import Base


class Repository(Base):
    __tablename__ = "repositories"
    __table_args__ = (
        CheckConstraint("char_length(btrim(name)) > 0", name="repositories_name_not_blank"),
        CheckConstraint("char_length(btrim(owner)) > 0", name="repositories_owner_not_blank"),
        CheckConstraint(
            "char_length(btrim(github_url)) > 0",
            name="repositories_github_url_not_blank",
        ),
        UniqueConstraint("github_url", name="repositories_github_url_key"),
        CheckConstraint(
            "commit_hash IS NULL OR char_length(commit_hash) BETWEEN 7 AND 64",
            name="repositories_commit_hash_length",
        ),
        CheckConstraint(
            "indexing_status IN ("
            "'pending', 'cloning', 'filtering', 'analyzed', 'parsing', 'parsed', 'embedding', 'ready', 'failed'"
            ")",
            name="repositories_indexing_status_check",
        ),
        Index("repositories_created_at_idx", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    owner: Mapped[str] = mapped_column(Text, nullable=False)
    github_url: Mapped[str] = mapped_column(Text, nullable=False)
    branch: Mapped[str] = mapped_column(Text, nullable=False, server_default="main")
    commit_hash: Mapped[str | None] = mapped_column(Text)
    indexing_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default="pending"
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    index_summary: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    files: Mapped[list["RepositoryFile"]] = relationship(
        back_populates="repository",
        cascade="all, delete-orphan",
    )
    chunks: Mapped[list["CodeChunk"]] = relationship(
        back_populates="repository",
        viewonly=True,
    )
    sessions: Mapped[list["ChatSession"]] = relationship(
        back_populates="repository",
        cascade="all, delete-orphan",
    )


class RepositoryFile(Base):
    __tablename__ = "repository_files"
    __table_args__ = (
        UniqueConstraint("repository_id", "file_path", name="repository_files_repo_path_key"),
        UniqueConstraint("id", "repository_id", name="repository_files_id_repository_key"),
        CheckConstraint(
            "char_length(btrim(file_path)) > 0",
            name="repository_files_path_not_blank",
        ),
        CheckConstraint(
            "char_length(btrim(language)) > 0",
            name="repository_files_language_not_blank",
        ),
        CheckConstraint(
            "char_length(btrim(file_hash)) > 0",
            name="repository_files_hash_not_blank",
        ),
        CheckConstraint("file_size >= 0", name="repository_files_file_size_check"),
        CheckConstraint("total_lines >= 0", name="repository_files_total_lines_check"),
        CheckConstraint(
            "parse_strategy IN ('pending', 'tree_sitter', 'python_ast', 'text_fallback', 'skipped')",
            name="repository_files_parse_strategy_check",
        ),
        Index("repository_files_repository_language_idx", "repository_id", "language"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    repository_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "repositories.id",
            ondelete="CASCADE",
            name="repository_files_repository_id_fkey",
        ),
        nullable=False,
    )
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(Text, nullable=False)
    file_hash: Mapped[str] = mapped_column(Text, nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_lines: Mapped[int] = mapped_column(Integer, nullable=False)
    parse_strategy: Mapped[str] = mapped_column(
        Text, nullable=False, server_default="pending"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    repository: Mapped[Repository] = relationship(back_populates="files")
    chunks: Mapped[list["CodeChunk"]] = relationship(
        back_populates="file",
        cascade="all, delete-orphan",
        passive_deletes=True,
        foreign_keys="[CodeChunk.file_id, CodeChunk.repository_id]",
    )


class CodeChunk(Base):
    __tablename__ = "code_chunks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["repository_id"],
            ["repositories.id"],
            ondelete="CASCADE",
            name="code_chunks_repository_id_fkey",
        ),
        ForeignKeyConstraint(
            ["file_id", "repository_id"],
            ["repository_files.id", "repository_files.repository_id"],
            ondelete="CASCADE",
            name="code_chunks_file_repository_fkey",
        ),
        UniqueConstraint(
            "file_id",
            "start_line",
            "end_line",
            "content_hash",
            name="code_chunks_identity_key",
        ),
        CheckConstraint(
            "char_length(btrim(symbol_type)) > 0",
            name="code_chunks_symbol_type_not_blank",
        ),
        CheckConstraint(
            "char_length(btrim(language)) > 0",
            name="code_chunks_language_not_blank",
        ),
        CheckConstraint("char_length(code_content) > 0", name="code_chunks_content_not_blank"),
        CheckConstraint("char_length(btrim(content_hash)) > 0", name="code_chunks_hash_not_blank"),
        CheckConstraint("start_line >= 1", name="code_chunks_start_line_check"),
        CheckConstraint("end_line >= start_line", name="code_chunks_end_line_check"),
        Index("code_chunks_repository_id_idx", "repository_id"),
        Index("code_chunks_symbol_name_idx", "repository_id", "symbol_name"),
        Index("code_chunks_content_tsv_idx", "content_tsv", postgresql_using="gin"),
        Index(
            "code_chunks_embedding_hnsw_idx",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    repository_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    file_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    symbol_name: Mapped[str | None] = mapped_column(Text)
    symbol_type: Mapped[str] = mapped_column(Text, nullable=False)
    parent_name: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(Text, nullable=False)
    code_content: Mapped[str] = mapped_column(Text, nullable=False)
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(DEFAULT_EMBEDDING_DIMENSIONS)
    )
    embedding_model: Mapped[str | None] = mapped_column(Text)
    content_tsv: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('simple', coalesce(symbol_name, '') || ' ' || code_content)",
            persisted=True,
        ),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    repository: Mapped[Repository] = relationship(
        back_populates="chunks",
        viewonly=True,
    )
    file: Mapped[RepositoryFile] = relationship(
        back_populates="chunks",
        foreign_keys="[CodeChunk.file_id, CodeChunk.repository_id]",
    )
