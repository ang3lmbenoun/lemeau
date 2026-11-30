"""companion voice: more personalities, an emoji level and a generation style

Revision ID: 0006
Revises: 0005
"""
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE companions DROP CONSTRAINT IF EXISTS companions_tone_check")
    op.execute("UPDATE companions SET tone='bestie' WHERE tone='coach'")
    op.execute("ALTER TABLE companions ADD CONSTRAINT companions_tone_check CHECK (tone IN ('plain','bestie','funny','teacher','direct'))")
    op.execute("ALTER TABLE companions ADD COLUMN emoji text NOT NULL DEFAULT 'none' CHECK (emoji IN ('none','rare','subtle','lots'))")
    op.execute("ALTER TABLE companions ADD COLUMN generation text NOT NULL DEFAULT 'plain' CHECK (generation IN ('plain','genz','millennial','genx'))")


def downgrade() -> None:
    op.execute("ALTER TABLE companions DROP COLUMN generation")
    op.execute("ALTER TABLE companions DROP COLUMN emoji")
    op.execute("ALTER TABLE companions DROP CONSTRAINT companions_tone_check")
    op.execute("UPDATE companions SET tone='teacher' WHERE tone IN ('plain','bestie','funny')")
    op.execute("ALTER TABLE companions ADD CONSTRAINT companions_tone_check CHECK (tone IN ('coach','direct','teacher'))")
