"""Per-workflow trigger state (poll cursor, last poll, last error).

Revision ID: 0003
Revises: 0002
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE trigger_state (
          workflow_id uuid PRIMARY KEY REFERENCES workflows(id) ON DELETE CASCADE,
          state jsonb NOT NULL DEFAULT '{}',
          updated_at timestamptz NOT NULL DEFAULT now()
        )""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS trigger_state")
