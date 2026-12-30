"""persisted auction risk score/grade/breakdown

Revision ID: 005_auction_risk_score
Revises: 004_user_favorites
Create Date: 2026-12-30 00:00:00.000000
"""
from alembic import op

revision = "005_auction_risk_score"
down_revision = "004_user_favorites"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE auctions
            ADD COLUMN IF NOT EXISTS risk_score NUMERIC(5, 2),
            ADD COLUMN IF NOT EXISTS risk_grade VARCHAR(16),
            ADD COLUMN IF NOT EXISTS risk_breakdown JSONB,
            ADD COLUMN IF NOT EXISTS risk_evaluated_at TIMESTAMPTZ;
        CREATE INDEX IF NOT EXISTS ix_auctions_risk_score ON auctions (risk_score);
    """)


def downgrade() -> None:
    op.execute("""
        DROP INDEX IF EXISTS ix_auctions_risk_score;
        ALTER TABLE auctions
            DROP COLUMN IF EXISTS risk_evaluated_at,
            DROP COLUMN IF EXISTS risk_breakdown,
            DROP COLUMN IF EXISTS risk_grade,
            DROP COLUMN IF EXISTS risk_score;
    """)
