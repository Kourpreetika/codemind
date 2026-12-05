"""Add analyzed status and ingestion summary.

Revision ID: 0002_ingestion_summary
Revises: 0001_initial_schema
Create Date: 2025-12-04
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0002_ingestion_summary"
down_revision: Union[str, None] = "0001_initial_schema"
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
            'embedding',
            'ready',
            'failed'
          )
        )
        """
    )
    op.execute("ALTER TABLE repositories ADD COLUMN index_summary jsonb")
    op.execute(
        """
        COMMENT ON COLUMN repositories.index_summary IS
          'Skip counts from the latest file scan. Parsing has not run yet when status is analyzed.'
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE repositories DROP COLUMN index_summary")
    op.execute(
        "ALTER TABLE repositories DROP CONSTRAINT repositories_indexing_status_check"
    )
    op.execute(
        """
        ALTER TABLE repositories
        ADD CONSTRAINT repositories_indexing_status_check
        CHECK (
          indexing_status IN (
            'pending', 'cloning', 'filtering', 'parsing', 'embedding', 'ready', 'failed'
          )
        )
        """
    )
