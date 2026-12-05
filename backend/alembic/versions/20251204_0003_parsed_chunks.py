"""Record parsed status and the parent symbol of a chunk.

Revision ID: 0003_parsed_chunks
Revises: 0002_ingestion_summary
Create Date: 2025-12-04
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0003_parsed_chunks"
down_revision: Union[str, None] = "0002_ingestion_summary"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE repositories DROP CONSTRAINT repositories_indexing_status_check"
    )
    op.execute(
        """
        ALTER TABLE repositories
        ADD CONSTRAINT repositories_indexing_status_check
        CHECK (
          indexing_status IN (
            'pending',
            'cloning',
            'filtering',
            'analyzed',
            'parsing',
            'parsed',
            'embedding',
            'ready',
            'failed'
          )
        )
        """
    )
    op.execute("ALTER TABLE code_chunks ADD COLUMN parent_name text")
    op.execute(
        """
        COMMENT ON COLUMN code_chunks.parent_name IS
          'Class, struct, or receiver that contains this symbol. Null for module-level symbols.'
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE code_chunks DROP COLUMN parent_name")
    op.execute(
        "ALTER TABLE repositories DROP CONSTRAINT repositories_indexing_status_check"
    )
    op.execute(
        """
        ALTER TABLE repositories
        ADD CONSTRAINT repositories_indexing_status_check
        CHECK (
          indexing_status IN (
            'pending',
            'cloning',
            'filtering',
            'analyzed',
            'parsing',
            'embedding',
            'ready',
            'failed'
          )
        )
        """
    )
