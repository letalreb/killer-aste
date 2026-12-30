"""subscriptions + monthly usage counters (SaaS entitlements)

Revision ID: 006_subscriptions_usage
Revises: 005_auction_risk_score
Create Date: 2026-12-30 00:00:00.000000
"""
from alembic import op

revision = "006_subscriptions_usage"
down_revision = "005_auction_risk_score"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS subscriptions (
            id                       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id                  UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
            plan_code                VARCHAR(32) NOT NULL,
            status                   VARCHAR(32) NOT NULL DEFAULT 'active',
            provider                 VARCHAR(32) NOT NULL DEFAULT 'none',
            provider_customer_id     VARCHAR(128),
            provider_subscription_id VARCHAR(128) UNIQUE,
            current_period_end       TIMESTAMPTZ,
            cancel_at_period_end     BOOLEAN NOT NULL DEFAULT FALSE,
            extra                    JSONB,
            created_at               TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at               TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS ix_subscriptions_user_id ON subscriptions (user_id);
        CREATE INDEX IF NOT EXISTS ix_subscriptions_status ON subscriptions (status);

        CREATE TABLE IF NOT EXISTS usage_records (
            id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id    UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
            feature    VARCHAR(64) NOT NULL,
            period     VARCHAR(7) NOT NULL,
            count      INTEGER NOT NULL DEFAULT 0,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_usage_user_feature_period UNIQUE (user_id, feature, period)
        );
        CREATE INDEX IF NOT EXISTS ix_usage_records_user_id ON usage_records (user_id);
    """)


def downgrade() -> None:
    op.execute("""
        DROP TABLE IF EXISTS usage_records;
        DROP TABLE IF EXISTS subscriptions;
    """)
