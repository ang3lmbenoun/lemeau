"""Phase 2: login sessions, companion, user profile, chat messages.

Revision ID: 0004
Revises: 0003
"""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

TECH = "('novice','comfortable','technical','expert')"


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN password_hash text")
    op.execute("""
        CREATE TABLE sessions (
          token_hash text PRIMARY KEY,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          created_at timestamptz NOT NULL DEFAULT now(),
          expires_at timestamptz NOT NULL
        )""")
    op.execute("CREATE INDEX sessions_user_idx ON sessions(user_id)")
    op.execute(f"""
        CREATE TABLE user_profiles (
          user_id uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
          profile jsonb NOT NULL DEFAULT '{{}}',
          tech_level_declared text CHECK (tech_level_declared IN {TECH}),
          tech_level_observed text CHECK (tech_level_observed IN {TECH}),
          known_terms text[] NOT NULL DEFAULT '{{}}',
          version int NOT NULL DEFAULT 1,
          updated_at timestamptz NOT NULL DEFAULT now()
        )""")
    op.execute("""
        CREATE TABLE companions (
          id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
          user_id uuid NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
          name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 24),
          tone text NOT NULL CHECK (tone IN ('coach','direct','teacher')),
          tone_notes text CHECK (char_length(tone_notes) <= 300),
          avatar jsonb NOT NULL DEFAULT '{}',
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now()
        )""")
    op.execute("""
        CREATE TABLE messages (
          id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          thread_id text NOT NULL,
          role text NOT NULL CHECK (role IN ('user','assistant','system')),
          content text NOT NULL,
          payload jsonb NOT NULL DEFAULT '{}',
          created_at timestamptz NOT NULL DEFAULT now()
        )""")
    op.execute("CREATE INDEX messages_thread_idx ON messages(user_id, thread_id, created_at)")


def downgrade() -> None:
    for t in ("messages", "companions", "user_profiles", "sessions"):
        op.execute(f"DROP TABLE IF EXISTS {t}")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS password_hash")
