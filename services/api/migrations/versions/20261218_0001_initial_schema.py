"""Initial ResumePilot AI 24-table schema with PostgreSQL FTS indexes

Revision ID: 20261218_0001
Revises:
Create Date: 2026-12-18 00:00:00
"""

from alembic import op
from app.core.database import Base
import app.models  # noqa: F401

revision = "20261218_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    if bind.dialect.name == "postgresql":
        op.execute(
            """
            CREATE INDEX IF NOT EXISTS ix_job_postings_fts
            ON job_postings
            USING GIN (
                to_tsvector(
                    'english',
                    coalesce(company_name, '') || ' ' ||
                    coalesce(original_title, '') || ' ' ||
                    coalesce(normalized_title, '') || ' ' ||
                    coalesce(location, '')
                )
            );
            """
        )
        op.execute(
            """
            CREATE INDEX IF NOT EXISTS ix_jd_versions_fts
            ON job_description_versions
            USING GIN (to_tsvector('english', coalesce(cleaned_description, '')));
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_jd_versions_fts;")
        op.execute("DROP INDEX IF EXISTS ix_job_postings_fts;")
    Base.metadata.drop_all(bind=bind)
