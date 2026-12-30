"""data trust: price history, freshness, expired status

Revision ID: 007_data_trust_freshness
Revises: 006_subscriptions_usage
Create Date: 2026-12-30 00:00:00.000000
"""
from alembic import op

revision = "007_data_trust_freshness"
down_revision = "006_subscriptions_usage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # New enum value for lots whose sale date passed unverified. ALTER TYPE
    # ... ADD VALUE cannot run inside a transaction block on old Postgres;
    # autocommit_block keeps it safe everywhere.
    with op.get_context().autocommit_block():
        op.execute(
            "ALTER TYPE auctionstatus ADD VALUE IF NOT EXISTS 'expired'"
        )
    op.execute("""
        ALTER TABLE auctions
            ADD COLUMN IF NOT EXISTS first_base_price NUMERIC(14, 2),
            ADD COLUMN IF NOT EXISTS price_drop_pct NUMERIC(6, 2),
            ADD COLUMN IF NOT EXISTS price_change_count INTEGER NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS last_price_change_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS last_verified_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS verification_state VARCHAR(16)
                NOT NULL DEFAULT 'unverified',
            ADD COLUMN IF NOT EXISTS consecutive_misses INTEGER NOT NULL DEFAULT 0;
        CREATE INDEX IF NOT EXISTS ix_auctions_status_date
            ON auctions (status, auction_date);
        CREATE INDEX IF NOT EXISTS ix_auctions_last_verified
            ON auctions (last_verified_at);

        CREATE TABLE IF NOT EXISTS auction_price_history (
            id UUID PRIMARY KEY,
            auction_id UUID NOT NULL REFERENCES auctions(id) ON DELETE CASCADE,
            observed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            base_price NUMERIC(14, 2),
            minimum_bid NUMERIC(14, 2),
            status VARCHAR(32),
            auction_date TIMESTAMPTZ,
            change_type VARCHAR(128) NOT NULL,
            source VARCHAR(64) NOT NULL,
            extra JSONB
        );
        CREATE INDEX IF NOT EXISTS ix_price_history_auction_id
            ON auction_price_history (auction_id);
        CREATE INDEX IF NOT EXISTS ix_price_history_observed_at
            ON auction_price_history (observed_at);

        -- Backfill: the current price is the first one we know about; rows
        -- stay 'unverified' until the next observation proves them fresh.
        UPDATE auctions
           SET first_base_price = base_price,
               price_drop_pct = 0
         WHERE first_base_price IS NULL AND base_price IS NOT NULL;
    """)


def downgrade() -> None:
    # The 'expired' enum value is left in place (Postgres cannot drop enum
    # values); rows using it are mapped back to 'failed' first.
    op.execute("""
        UPDATE auctions SET status = 'failed' WHERE status = 'expired';
        DROP TABLE IF EXISTS auction_price_history;
        DROP INDEX IF EXISTS ix_auctions_last_verified;
        DROP INDEX IF EXISTS ix_auctions_status_date;
        ALTER TABLE auctions
            DROP COLUMN IF EXISTS consecutive_misses,
            DROP COLUMN IF EXISTS verification_state,
            DROP COLUMN IF EXISTS last_verified_at,
            DROP COLUMN IF EXISTS last_price_change_at,
            DROP COLUMN IF EXISTS price_change_count,
            DROP COLUMN IF EXISTS price_drop_pct,
            DROP COLUMN IF EXISTS first_base_price;
    """)
