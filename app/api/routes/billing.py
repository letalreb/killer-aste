"""
Billing endpoints.

GET  /billing/plans     – public plan catalog (pricing page / paywall)
GET  /billing/me        – current plan + entitlements + subscription state
POST /billing/checkout  – start a checkout with the configured provider
POST /billing/webhook   – provider webhook (signature-verified, idempotent)

No real keys live in the repo: provider + secrets come from the environment
(BILLING_PROVIDER, STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Literal, Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_db_user
from app.billing.entitlements import plan_for_user
from app.billing.plans import PLANS, get_plan
from app.billing.provider import (
    BillingNotConfigured,
    WebhookVerificationError,
    get_billing_provider,
)
from app.db.database import get_db
from app.db.models import Subscription, User

log = structlog.get_logger(__name__)
router = APIRouter(prefix="/billing", tags=["billing"])


class CheckoutRequest(BaseModel):
    plan_code: Literal["scout", "investor", "pro_team"]
    interval: Literal["monthly", "annual"] = "monthly"


@router.get("/plans")
async def list_plans() -> list[dict]:
    return [PLANS[code].to_dict() for code in ("free", "scout", "investor", "pro_team")]


@router.get("/me")
async def billing_me(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_db_user),
) -> dict:
    plan, subscription = await plan_for_user(db, user)
    return {
        "plan": plan.to_dict(),
        "entitlements": dict(plan.features),
        "subscription": (
            {
                "status": subscription.status,
                "plan_code": subscription.plan_code,
                "provider": subscription.provider,
                "current_period_end": subscription.current_period_end,
                "cancel_at_period_end": subscription.cancel_at_period_end,
            }
            if subscription is not None
            else None
        ),
    }


@router.post("/checkout")
async def create_checkout(
    body: CheckoutRequest,
    user: User = Depends(get_current_db_user),
) -> dict:
    provider = get_billing_provider()
    try:
        session = await provider.create_checkout(
            user_id=str(user.id),
            email=user.email,
            plan=get_plan(body.plan_code),
            interval=body.interval,
        )
    except BillingNotConfigured as exc:
        raise HTTPException(
            status_code=501,
            detail={
                "code": "billing_not_configured",
                "message": "I pagamenti non sono ancora attivi.",
            },
        ) from exc
    return {
        "checkout_url": session.url,
        "session_id": session.id,
        "provider": session.provider,
    }


def _parse_period_end(value) -> Optional[datetime]:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


async def apply_webhook_event(db: AsyncSession, event: dict) -> str:
    """Mirror a provider subscription event into the DB (idempotent).

    Accepts Stripe-shaped events; the fake provider sends the same shape.
    Returns a short outcome string for logging/tests.
    """
    event_type = event.get("type", "")
    obj = (event.get("data") or {}).get("object") or {}
    metadata = obj.get("metadata") or {}
    user_id_raw = metadata.get("user_id") or obj.get("client_reference_id")
    plan_code = metadata.get("plan_code")
    if not user_id_raw or plan_code not in PLANS:
        return "ignored_missing_metadata"
    try:
        user_id = uuid.UUID(str(user_id_raw))
    except ValueError:
        return "ignored_bad_user_id"
    if await db.get(User, user_id) is None:
        return "ignored_unknown_user"

    provider_subscription_id = obj.get("subscription") or obj.get("id")
    status = obj.get("status") or (
        "active" if event_type == "checkout.session.completed" else "active"
    )
    if event_type == "customer.subscription.deleted":
        status = "canceled"

    existing = None
    if provider_subscription_id:
        existing = (
            await db.execute(
                select(Subscription).where(
                    Subscription.provider_subscription_id == provider_subscription_id
                )
            )
        ).scalar_one_or_none()
    if existing is None:
        existing = Subscription(
            user_id=user_id,
            plan_code=plan_code,
            provider="stripe" if event_type.startswith(("checkout.", "customer.")) else "fake",
            provider_subscription_id=provider_subscription_id,
        )
        db.add(existing)
    existing.plan_code = plan_code
    existing.status = status
    existing.provider_customer_id = obj.get("customer") or existing.provider_customer_id
    existing.current_period_end = (
        _parse_period_end(obj.get("current_period_end"))
        or existing.current_period_end
    )
    existing.cancel_at_period_end = bool(obj.get("cancel_at_period_end", False))
    await db.flush()
    return f"applied:{status}"


@router.post("/webhook")
async def billing_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    payload = await request.body()
    provider = get_billing_provider()
    try:
        event = provider.verify_webhook(payload, dict(request.headers))
    except BillingNotConfigured as exc:
        raise HTTPException(status_code=501, detail="Billing not configured") from exc
    except WebhookVerificationError as exc:
        raise HTTPException(status_code=400, detail="Invalid webhook signature") from exc
    outcome = await apply_webhook_event(db, event)
    await db.commit()
    log.info("billing.webhook", type=event.get("type"), outcome=outcome)
    return {"received": True, "outcome": outcome}
