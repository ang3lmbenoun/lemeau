"""guest sessions for the public demo, and an in-app feedback box

Revision ID: 0009
Revises: 0008
"""
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN is_guest boolean NOT NULL DEFAULT false, ADD COLUMN guest_expires_at timestamptz")
    op.execute("CREATE INDEX users_guest_expiry ON users (guest_expires_at) WHERE is_guest")
    op.execute("""
        CREATE TABLE feedback (
          id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
          user_id uuid REFERENCES users(id) ON DELETE SET NULL,
          is_guest boolean NOT NULL DEFAULT false,
          message text NOT NULL,
          page text,
          created_at timestamptz NOT NULL DEFAULT now()
        )""")


def downgrade() -> None:
    op.execute("DROP TABLE feedback")
    op.execute("DROP INDEX users_guest_expiry")
    op.execute("ALTER TABLE users DROP COLUMN guest_expires_at, DROP COLUMN is_guest")
