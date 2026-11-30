"""rehearsals: a batch of dry runs over recent events, with a plain-words report

Revision ID: 0005
Revises: 0004
"""
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE rehearsals (
          id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
          workflow_id uuid NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
          version_id uuid NOT NULL REFERENCES workflow_versions(id),
          status text NOT NULL DEFAULT 'running' CHECK (status IN ('running','passed','failed')),
          report jsonb,
          created_at timestamptz NOT NULL DEFAULT now(),
          finished_at timestamptz
        )""")
    op.execute("CREATE INDEX rehearsals_workflow_recent ON rehearsals (workflow_id, created_at DESC)")
    op.execute("ALTER TABLE runs ADD COLUMN rehearsal_id uuid REFERENCES rehearsals(id) ON DELETE CASCADE")
    op.execute("CREATE INDEX runs_rehearsal ON runs (rehearsal_id) WHERE rehearsal_id IS NOT NULL")


def downgrade() -> None:
    op.execute("ALTER TABLE runs DROP COLUMN IF EXISTS rehearsal_id")
    op.execute("DROP TABLE IF EXISTS rehearsals")
