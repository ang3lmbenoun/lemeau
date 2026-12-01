"""notifications: one plain-words message per failed live run, shown in the app and emailed when email is set up

Revision ID: 0008
Revises: 0007
"""
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE notifications (
          id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          workflow_id uuid REFERENCES workflows(id) ON DELETE CASCADE,
          run_id uuid UNIQUE REFERENCES runs(id) ON DELETE CASCADE,
          title text NOT NULL,
          body text NOT NULL,
          action text NOT NULL DEFAULT 'none' CHECK (action IN ('reconnect','edit','retry','wait','none')),
          app text,
          created_at timestamptz NOT NULL DEFAULT now(),
          read_at timestamptz,
          emailed_at timestamptz
        )""")
    op.execute("CREATE INDEX notifications_user_recent ON notifications (user_id, created_at DESC)")


def downgrade() -> None:
    op.execute("DROP TABLE notifications")
