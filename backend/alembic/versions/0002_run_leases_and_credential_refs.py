"""Run lease ownership, claim counting, retry scheduling, and credential refs.

Revision ID: 0002
Revises: 0001
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE runs
          ADD COLUMN lease_owner text,
          ADD COLUMN claim_count integer NOT NULL DEFAULT 0,
          ADD COLUMN available_at timestamptz NOT NULL DEFAULT now()""")
    op.execute("CREATE INDEX runs_claimable ON runs (status, available_at)")
    op.execute("ALTER TABLE credentials ADD COLUMN ref text")
    op.execute("ALTER TABLE credentials ADD CONSTRAINT credentials_user_ref UNIQUE (user_id, ref)")


def downgrade() -> None:
    op.execute("ALTER TABLE credentials DROP CONSTRAINT IF EXISTS credentials_user_ref")
    op.execute("ALTER TABLE credentials DROP COLUMN IF EXISTS ref")
    op.execute("DROP INDEX IF EXISTS runs_claimable")
    op.execute("ALTER TABLE runs DROP COLUMN IF EXISTS available_at, DROP COLUMN IF EXISTS claim_count, DROP COLUMN IF EXISTS lease_owner")
