"""Area B: plans, entitlements, billing provider abstraction, webhook."""
from __future__ import annotations

import hashlib
import hmac
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.billing.entitlements import (
    effective_favorites_limit,
    period_key,
    resolve_plan_code,
    upgrade_required,
)
from app.billing.plans import PLANS, get_plan, minimum_plan_for
from app.billing.provider import (
    BillingNotConfigured,
    FakeProvider,
    NoneProvider,
    WebhookVerificationError,
    stripe_checkout_payload,
    verify_stripe_signature,
)
from app.db.models import Subscription, User, UserRole


def test_plan_catalog_prices_and_annual_discount():
    assert PLANS["scout"].price_monthly_eur == 19
    assert PLANS["investor"].price_monthly_eur == 49
    assert PLANS["pro_team"].price_monthly_eur == 119
    for code in ("scout", "investor", "pro_team"):
        assert PLANS[code].price_annual_eur == PLANS[code].price_monthly_eur * 10


def test_minimum_plan_for_gated_features():
    assert minimum_plan_for("export_csv") == "investor"
    assert minimum_plan_for("pipeline") == "investor"
    assert minimum_plan_for("max_favorites") == "scout"


def _sub(plan="scout", status="active", period_end=None):
    return Subscription(
        user_id=uuid.uuid4(), plan_code=plan, status=status,
        current_period_end=period_end,
    )


def test_resolve_plan_legacy_roles():
    assert resolve_plan_code(UserRole.STANDARD, None) == "free"
    assert resolve_plan_code(UserRole.PREMIUM, None) == "investor"
    assert resolve_plan_code(UserRole.ADMIN, None) == "pro_team"


def test_resolve_plan_subscription_wins_and_canceled_grace():
    now = datetime.now(timezone.utc)
    assert resolve_plan_code(UserRole.STANDARD, _sub("investor"), now) == "investor"
    canceled_in_period = _sub("scout", "canceled", now + timedelta(days=5))
    assert resolve_plan_code(UserRole.STANDARD, canceled_in_period, now) == "scout"
    canceled_expired = _sub("scout", "canceled", now - timedelta(days=1))
    assert resolve_plan_code(UserRole.STANDARD, canceled_expired, now) == "free"


def test_upgrade_required_is_structured_402():
    exc = upgrade_required("export_csv", "free")
    assert exc.status_code == 402
    assert exc.detail["code"] == "upgrade_required"
    assert exc.detail["required_plan"] == "investor"
    assert exc.detail["current_plan"] == "free"


def test_effective_favorites_limit_plan_vs_manual_override():
    premium = User(google_sub="p", email="p@x.it", name="P",
                   role=UserRole.PREMIUM, max_favorites=10)
    assert effective_favorites_limit(premium, get_plan("investor")) == 500
    manual = User(google_sub="m", email="m@x.it", name="M",
                  role=UserRole.STANDARD, max_favorites=2)
    assert effective_favorites_limit(manual, get_plan("free")) == 2


def test_period_key_format():
    assert period_key(datetime(2026, 12, 30, tzinfo=timezone.utc)) == "2026-12"


@pytest.mark.asyncio
async def test_fake_provider_checkout_and_none_provider():
    session = await FakeProvider().create_checkout(
        user_id="u1", email="u@x.it", plan=get_plan("investor"), interval="annual"
    )
    assert session.url and session.provider == "fake"
    with pytest.raises(BillingNotConfigured):
        await NoneProvider().create_checkout(
            user_id="u1", email="u@x.it", plan=get_plan("scout"), interval="monthly"
        )


def test_stripe_payload_amounts_and_metadata():
    payload = stripe_checkout_payload(
        user_id="u1", email="u@x.it", plan=get_plan("investor"),
        interval="annual", success_url="https://x/ok", cancel_url="https://x/no",
    )
    assert payload["line_items[0][price_data][unit_amount]"] == "49000"
    assert payload["line_items[0][price_data][recurring][interval]"] == "year"
    assert payload["metadata[plan_code]"] == "investor"


def test_stripe_signature_verification():
    secret = "whsec_test"
    payload = b'{"type":"checkout.session.completed"}'
    ts = str(int(time.time()))
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    verify_stripe_signature(payload, f"t={ts},v1={sig}", secret)  # no raise
    with pytest.raises(WebhookVerificationError):
        verify_stripe_signature(payload, f"t={ts},v1={'0' * 64}", secret)
    with pytest.raises(WebhookVerificationError):
        verify_stripe_signature(payload, "garbage", secret)


@pytest.mark.asyncio
async def test_webhook_apply_idempotent_upsert():
    from app.api.routes.billing import apply_webhook_event

    user = User(id=uuid.uuid4(), google_sub="w", email="w@x.it", name="W")
    store = {}

    class FakeDB:
        async def get(self, model, pk):
            return user if pk == user.id else None

        async def execute(self, stmt):
            class R:
                def scalar_one_or_none(self_inner):
                    return store.get("sub")
            return R()

        def add(self, obj):
            store["sub"] = obj

        async def flush(self):
            pass

    event = {
        "type": "checkout.session.completed",
        "data": {"object": {
            "id": "cs_1", "subscription": "sub_1", "customer": "cus_1",
            "metadata": {"user_id": str(user.id), "plan_code": "investor"},
        }},
    }
    db = FakeDB()
    assert await apply_webhook_event(db, event) == "applied:active"
    assert store["sub"].plan_code == "investor"
    # Re-delivery of the same event updates the same row, no duplicate.
    assert await apply_webhook_event(db, event) == "applied:active"
    assert await apply_webhook_event(db, {"type": "x", "data": {"object": {}}}) \
        == "ignored_missing_metadata"
