"""
Entitlement resolution + API gating.

Resolution order:
1. An active/trialing subscription (or one cancelled but still in period).
2. Legacy role mapping: admin -> pro_team, premium -> investor.
3. Free.

Gating failures raise HTTP 402 with a structured detail the paywall UI
renders directly: {code, feature, current_plan, required_plan, message}.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing.plans import PLANS, Plan, get_plan, minimum_plan_for, plan_rank
from app.db.models import Subscription, UsageRecord, User, UserRole

_ACTIVE_STATUSES = {"active", "trialing", "past_due"}
_ROLE_PLAN = {UserRole.ADMIN: "pro_team", UserRole.PREMIUM: "investor"}
_ROLE_DEFAULT_FAVORITES = {
    UserRole.STANDARD: 3,
    UserRole.PREMIUM: 10,
    UserRole.ADMIN: 999,
}


def resolve_plan_code(
    role: UserRole,
    subscription: Optional[Subscription],
    now: Optional[datetime] = None,
) -> str:
    now = now or datetime.now(timezone.utc)
    if subscription is not None and subscription.plan_code in PLANS:
        if subscription.status in _ACTIVE_STATUSES:
            return subscription.plan_code
        if (
            subscription.status == "canceled"
            and subscription.current_period_end is not None
            and subscription.current_period_end > now
        ):
            return subscription.plan_code
    return _ROLE_PLAN.get(role, "free")


async def current_subscription(
    db: AsyncSession, user_id: uuid.UUID
) -> Optional[Subscription]:
    result = await db.execute(
        select(Subscription)
        .where(Subscription.user_id == user_id)
        .order_by(Subscription.updated_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def plan_for_user(db: AsyncSession, user: User) -> tuple[Plan, Optional[Subscription]]:
    subscription = await current_subscription(db, user.id)
    return get_plan(resolve_plan_code(user.role, subscription)), subscription


def upgrade_required(feature: str, current_plan: str) -> HTTPException:
    required = minimum_plan_for(feature)
    return HTTPException(
        status_code=402,
        detail={
            "code": "upgrade_required",
            "feature": feature,
            "current_plan": current_plan,
            "required_plan": required,
            "message": (
                f"Questa funzione richiede il piano "
                f"{PLANS[required].name if required else 'superiore'}."
            ),
        },
    )


async def ensure_feature(db: AsyncSession, user: User, feature: str) -> Plan:
    """Return the user's plan, or raise 402 if the feature is not included."""
    plan, _ = await plan_for_user(db, user)
    value = plan.features.get(feature)
    included = value is None or (isinstance(value, bool) and value) or (
        isinstance(value, (int, float)) and value > 0
    ) or (isinstance(value, str) and value not in ("", "none", "basic"))
    if not included:
        raise upgrade_required(feature, plan.code)
    return plan


def period_key(now: Optional[datetime] = None) -> str:
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m")


async def consume_quota(
    db: AsyncSession, user: User, feature: str, limit: Optional[int]
) -> int:
    """Increment the monthly counter; raise 402 when the plan quota is spent.

    ``limit=None`` means unlimited (still counted, for analytics/cost control).
    """
    stmt = (
        pg_insert(UsageRecord)
        .values(
            user_id=user.id, feature=feature, period=period_key(), count=1
        )
        .on_conflict_do_update(
            constraint="uq_usage_user_feature_period",
            set_={"count": UsageRecord.count + 1},
        )
        .returning(UsageRecord.count)
    )
    count = int((await db.execute(stmt)).scalar_one())
    if limit is not None and count > limit:
        plan, _ = await plan_for_user(db, user)
        raise upgrade_required(feature, plan.code)
    return count


def effective_favorites_limit(user: User, plan: Plan) -> int:
    """Plan limit, unless an admin set a manual per-user override.

    users.max_favorites holds the legacy role default (3/10/999); any other
    value is a deliberate manual override and wins over the plan.
    """
    if user.max_favorites != _ROLE_DEFAULT_FAVORITES.get(user.role, 3):
        return user.max_favorites
    return int(plan.features.get("max_favorites") or 3)


def plan_at_least(code: str, minimum: str) -> bool:
    return plan_rank(code) >= plan_rank(minimum)
