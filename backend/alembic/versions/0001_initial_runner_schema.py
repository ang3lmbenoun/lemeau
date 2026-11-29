"""Phase 1 runner schema: users, credentials, workflows, versions, trigger events, runs, run steps.

Revision ID: 0001
Revises:
"""
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

STATEMENTS = [
    """
    CREATE TABLE users (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      email text NOT NULL UNIQUE,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    """
    CREATE TABLE credentials (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      provider text NOT NULL,
      account_label text,
      scopes text[] NOT NULL DEFAULT '{}',
      secret_enc bytea NOT NULL,
      key_id text NOT NULL,
      status text NOT NULL DEFAULT 'healthy'
        CHECK (status IN ('healthy','expiring','needs_reconnect','revoked')),
      expires_at timestamptz,
      refresh_token_issued_at timestamptz,
      last_verified_at timestamptz,
      last_error jsonb,
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX credentials_user_provider ON credentials (user_id, provider)",
    """
    CREATE TABLE workflows (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      name text NOT NULL,
      status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft','active','paused','error')),
      current_version_id uuid,
      created_by text NOT NULL DEFAULT 'user' CHECK (created_by IN ('user','companion','template')),
      created_at timestamptz NOT NULL DEFAULT now()
    )""",
    """
    CREATE TABLE workflow_versions (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      workflow_id uuid NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
      version integer NOT NULL CHECK (version >= 1),
      spec jsonb NOT NULL,
      plain_summary text,
      spec_hash text NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE (workflow_id, version)
    )""",
    """
    ALTER TABLE workflows
      ADD CONSTRAINT workflows_current_version_fk
      FOREIGN KEY (current_version_id) REFERENCES workflow_versions(id)""",
    "CREATE INDEX workflows_user ON workflows (user_id)",
    """
    CREATE TABLE trigger_events (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      workflow_id uuid NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
      event_key text NOT NULL,
      payload jsonb NOT NULL,
      received_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE (workflow_id, event_key)
    )""",
    "CREATE INDEX trigger_events_recent ON trigger_events (workflow_id, received_at DESC)",
    """
    CREATE TABLE runs (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      workflow_id uuid NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
      version_id uuid NOT NULL REFERENCES workflow_versions(id),
      trigger_event_id uuid REFERENCES trigger_events(id),
      mode text NOT NULL DEFAULT 'live' CHECK (mode IN ('live','rehearsal')),
      status text NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued','running','succeeded','succeeded_with_warnings','failed','needs_user','cancelled')),
      created_at timestamptz NOT NULL DEFAULT now(),
      started_at timestamptz,
      finished_at timestamptz,
      lease_until timestamptz,
      error_code text,
      error_facts jsonb,
      explained_at timestamptz,
      UNIQUE (trigger_event_id, mode)
    )""",
    "CREATE INDEX runs_status_lease ON runs (status, lease_until)",
    "CREATE INDEX runs_workflow_recent ON runs (workflow_id, created_at DESC)",
    """
    CREATE TABLE run_steps (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      run_id uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
      step_id text NOT NULL,
      attempt integer NOT NULL DEFAULT 1 CHECK (attempt >= 1),
      status text NOT NULL
        CHECK (status IN ('queued','running','succeeded','retrying','failed','needs_user','skipped')),
      input jsonb,
      output jsonb,
      simulated boolean NOT NULL DEFAULT false,
      idempotency_key text,
      error_code text,
      error_raw jsonb,
      started_at timestamptz,
      finished_at timestamptz,
      next_retry_at timestamptz,
      UNIQUE (run_id, step_id, attempt)
    )""",
    """
    CREATE UNIQUE INDEX run_steps_effect_once
      ON run_steps (idempotency_key)
      WHERE status = 'succeeded' AND simulated = false AND idempotency_key IS NOT NULL""",
    "CREATE INDEX run_steps_run ON run_steps (run_id)",
]

DROP_ORDER = ["run_steps", "runs", "trigger_events", "workflows", "workflow_versions", "credentials", "users"]


def upgrade() -> None:
    for stmt in STATEMENTS:
        op.execute(stmt)


def downgrade() -> None:
    op.execute("ALTER TABLE workflows DROP CONSTRAINT IF EXISTS workflows_current_version_fk")
    for table in DROP_ORDER:
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
