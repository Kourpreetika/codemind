"""Values shared by the schema, configuration, and health checks."""

APP_VERSION = "0.8.0"
PHASE = 8

# jina-embeddings-v2-base-code. The migration creates vector(768).
DEFAULT_EMBEDDING_DIMENSIONS = 768

EXPECTED_TABLES: tuple[str, ...] = (
    "repositories",
    "repository_files",
    "code_chunks",
    "chat_sessions",
    "chat_messages",
)
