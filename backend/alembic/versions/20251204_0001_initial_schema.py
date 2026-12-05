"""Initial CodeMind schema with pgvector.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2025-12-04

The embedding column is vector(768), matching jina-embeddings-v2-base-code.
Change it only together with EMBEDDING_DIMENSIONS.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION set_updated_at()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
          NEW.updated_at = now();
          RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TABLE repositories (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          name text NOT NULL,
          owner text NOT NULL,
          github_url text NOT NULL,
          branch text NOT NULL DEFAULT 'main',
          commit_hash text,
          indexing_status text NOT NULL DEFAULT 'pending',
          error_message text,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          last_indexed_at timestamptz,
          CONSTRAINT repositories_name_not_blank CHECK (char_length(btrim(name)) > 0),
          CONSTRAINT repositories_owner_not_blank CHECK (char_length(btrim(owner)) > 0),
          CONSTRAINT repositories_github_url_not_blank CHECK (char_length(btrim(github_url)) > 0),
          CONSTRAINT repositories_github_url_key UNIQUE (github_url),
          CONSTRAINT repositories_commit_hash_length CHECK (
            commit_hash IS NULL OR char_length(commit_hash) BETWEEN 7 AND 64
          ),
          CONSTRAINT repositories_indexing_status_check CHECK (
            indexing_status IN (
              'pending', 'cloning', 'filtering', 'parsing', 'embedding', 'ready', 'failed'
            )
          )
        )
        """
    )
    op.execute(
        """
        CREATE INDEX repositories_created_at_idx
        ON repositories (created_at DESC)
        """
    )
    op.execute(
        """
        CREATE TRIGGER repositories_set_updated_at
        BEFORE UPDATE ON repositories
        FOR EACH ROW
        EXECUTE FUNCTION set_updated_at()
        """
    )
    op.execute(
        """
        CREATE TABLE repository_files (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          repository_id bigint NOT NULL,
          file_path text NOT NULL,
          language text NOT NULL,
          file_hash text NOT NULL,
          file_size bigint NOT NULL,
          total_lines integer NOT NULL,
          parse_strategy text NOT NULL DEFAULT 'pending',
          created_at timestamptz NOT NULL DEFAULT now(),
          CONSTRAINT repository_files_repository_id_fkey
            FOREIGN KEY (repository_id) REFERENCES repositories (id) ON DELETE CASCADE,
          CONSTRAINT repository_files_repo_path_key UNIQUE (repository_id, file_path),
          CONSTRAINT repository_files_id_repository_key UNIQUE (id, repository_id),
          CONSTRAINT repository_files_path_not_blank CHECK (char_length(btrim(file_path)) > 0),
          CONSTRAINT repository_files_language_not_blank CHECK (char_length(btrim(language)) > 0),
          CONSTRAINT repository_files_hash_not_blank CHECK (char_length(btrim(file_hash)) > 0),
          CONSTRAINT repository_files_file_size_check CHECK (file_size >= 0),
          CONSTRAINT repository_files_total_lines_check CHECK (total_lines >= 0),
          CONSTRAINT repository_files_parse_strategy_check CHECK (
            parse_strategy IN ('pending', 'tree_sitter', 'python_ast', 'text_fallback', 'skipped')
          )
        )
        """
    )
    op.execute(
        """
        CREATE INDEX repository_files_repository_language_idx
        ON repository_files (repository_id, language)
        """
    )
    op.execute(
        """
        CREATE TABLE code_chunks (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          repository_id bigint NOT NULL,
          file_id bigint NOT NULL,
          symbol_name text,
          symbol_type text NOT NULL,
          language text NOT NULL,
          code_content text NOT NULL,
          start_line integer NOT NULL,
          end_line integer NOT NULL,
          content_hash text NOT NULL,
          embedding vector(768),
          embedding_model text,
          content_tsv tsvector GENERATED ALWAYS AS (
            to_tsvector(
              'simple',
              coalesce(symbol_name, '') || ' ' || code_content
            )
          ) STORED,
          created_at timestamptz NOT NULL DEFAULT now(),
          CONSTRAINT code_chunks_repository_id_fkey
            FOREIGN KEY (repository_id) REFERENCES repositories (id) ON DELETE CASCADE,
          CONSTRAINT code_chunks_file_repository_fkey
            FOREIGN KEY (file_id, repository_id)
            REFERENCES repository_files (id, repository_id) ON DELETE CASCADE,
          CONSTRAINT code_chunks_identity_key
            UNIQUE (file_id, start_line, end_line, content_hash),
          CONSTRAINT code_chunks_symbol_type_not_blank CHECK (char_length(btrim(symbol_type)) > 0),
          CONSTRAINT code_chunks_language_not_blank CHECK (char_length(btrim(language)) > 0),
          CONSTRAINT code_chunks_content_not_blank CHECK (char_length(code_content) > 0),
          CONSTRAINT code_chunks_hash_not_blank CHECK (char_length(btrim(content_hash)) > 0),
          CONSTRAINT code_chunks_start_line_check CHECK (start_line >= 1),
          CONSTRAINT code_chunks_end_line_check CHECK (end_line >= start_line)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX code_chunks_repository_id_idx
        ON code_chunks (repository_id)
        """
    )
    op.execute(
        """
        CREATE INDEX code_chunks_symbol_name_idx
        ON code_chunks (repository_id, symbol_name)
        """
    )
    op.execute(
        """
        CREATE INDEX code_chunks_content_tsv_idx
        ON code_chunks USING gin (content_tsv)
        """
    )
    op.execute(
        """
        CREATE INDEX code_chunks_embedding_hnsw_idx
        ON code_chunks USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
        """
    )
    op.execute(
        """
        CREATE TABLE chat_sessions (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          repository_id bigint NOT NULL,
          title text NOT NULL DEFAULT 'New chat',
          created_at timestamptz NOT NULL DEFAULT now(),
          CONSTRAINT chat_sessions_repository_id_fkey
            FOREIGN KEY (repository_id) REFERENCES repositories (id) ON DELETE CASCADE,
          CONSTRAINT chat_sessions_title_not_blank CHECK (char_length(btrim(title)) > 0)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX chat_sessions_repository_id_idx
        ON chat_sessions (repository_id, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE TABLE chat_messages (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          session_id bigint NOT NULL,
          role text NOT NULL,
          content text NOT NULL,
          citations jsonb,
          created_at timestamptz NOT NULL DEFAULT now(),
          CONSTRAINT chat_messages_session_id_fkey
            FOREIGN KEY (session_id) REFERENCES chat_sessions (id) ON DELETE CASCADE,
          CONSTRAINT chat_messages_role_check CHECK (role IN ('user', 'assistant', 'system')),
          CONSTRAINT chat_messages_content_not_blank CHECK (char_length(content) > 0)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX chat_messages_session_created_idx
        ON chat_messages (session_id, created_at)
        """
    )
    op.execute(
        """
        COMMENT ON TABLE repositories IS
          'Connected GitHub repositories and their indexing state.'
        """
    )
    op.execute(
        """
        COMMENT ON TABLE repository_files IS
          'Source files kept after filtering, with a content hash for incremental indexing.'
        """
    )
    op.execute(
        """
        COMMENT ON TABLE code_chunks IS
          'Structure-aware code chunks. Embeddings are written during indexing, not during chat.'
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN code_chunks.embedding IS
          'Code embedding. vector(768) matches jina-embeddings-v2-base-code.'
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN code_chunks.content_tsv IS
          'Keyword index using the simple dictionary so code identifiers are not stemmed.'
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN chat_messages.citations IS
          'Source references returned with an assistant answer.'
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS chat_messages")
    op.execute("DROP TABLE IF EXISTS chat_sessions")
    op.execute("DROP TABLE IF EXISTS code_chunks")
    op.execute("DROP TABLE IF EXISTS repository_files")
    op.execute("DROP TABLE IF EXISTS repositories")
    op.execute("DROP FUNCTION IF EXISTS set_updated_at()")
    op.execute("DROP EXTENSION IF EXISTS vector")
