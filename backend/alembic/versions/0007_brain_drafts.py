"""brain_drafts: the proposal a person is reviewing, so it survives a page refresh

Revision ID: 0007
Revises: 0006
"""
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE brain_drafts (
          user_id uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
          message text NOT NULL,
          proposal jsonb NOT NULL,
          answers jsonb NOT NULL DEFAULT '{}'::jsonb,
          updated_at timestamptz NOT NULL DEFAULT now()
        )""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS brain_drafts")
