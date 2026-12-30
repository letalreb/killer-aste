"""
Data-trust primitives: observation diffing, refresh cadence, reconciliation.

Pure functions (no DB, no network) so the rules that decide whether a lot is
"verified", "stale", "missing" or "expired" — and whether a price drop
happened — are unit-testable with fixtures.

Vocabulary
──────────
verification_state  verified   seen at the source within its cadence
                    stale      not seen for longer than its cadence allows
                    missing    detail page gone (404) on consecutive checks
                    unverified never observed since tracking began (legacy rows)
status "expired"    auction date passed and the outcome was never verified
                    at the source: closed, but we do not claim an outcome.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

# Default cadence: how old the last verification may be, by urgency.
# Overridable from config.yaml → ingestion.refresh.
DEFAULT_REFRESH_CFG: dict = {
    "enabled": True,
    "max_items_per_run": 40,
    "urgent_within_days": 7,
    "urgent_interval_hours": 12,
    "near_within_days": 30,
    "near_interval_hours": 48,
    "far_interval_hours": 168,  # weekly
    "missing_misses_to_suspend": 2,
    "expired_grace_hours": 24,
}

TERMINAL_STATUSES = {"completed", "failed", "cancelled", "expired"}
OPEN_STATUSES = {"scheduled", "ongoing"}


def _aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class Snapshot:
    """The auction facts one observation can change."""

    base_price: Optional[Decimal] = None
    minimum_bid: Optional[Decimal] = None
    status: Optional[str] = None
    auction_date: Optional[datetime] = None


def detect_changes(old: Optional[Snapshot], new: Snapshot) -> list[str]:
    """
    Change types between the stored snapshot and a fresh observation.

    ``old=None`` (first time we see the lot) → ["initial"].  A field that is
    None in the new observation never counts as a change: sources omit
    fields, and an omission must not erase or "change" known data.
    """
    if old is None:
        return ["initial"]
    changes: list[str] = []
    if (
        new.base_price is not None
        and old.base_price is not None
        and new.base_price != old.base_price
    ):
        changes.append(
            "price_drop" if new.base_price < old.base_price else "price_increase"
        )
    elif new.base_price is not None and old.base_price is None:
        changes.append("price_set")
    if new.status and old.status and new.status != old.status:
        changes.append("status_change")
    old_date, new_date = _aware(old.auction_date), _aware(new.auction_date)
    if new_date and old_date and new_date != old_date:
        changes.append("date_change")
    return changes


def price_drop_pct(
    first_base_price: Optional[Decimal], current_base_price: Optional[Decimal]
) -> Optional[float]:
    """Total ribasso vs the first observed base price, in percent (≥0)."""
    if not first_base_price or not current_base_price:
        return None
    if first_base_price <= 0 or current_base_price >= first_base_price:
        return 0.0
    return round(
        float((first_base_price - current_base_price) / first_base_price * 100), 2
    )


def refresh_interval(
    auction_date: Optional[datetime], now: datetime, cfg: dict | None = None
) -> timedelta:
    """How often a lot must be re-verified, by time left to the sale."""
    cfg = {**DEFAULT_REFRESH_CFG, **(cfg or {})}
    date = _aware(auction_date)
    if date is None:
        return timedelta(hours=float(cfg["near_interval_hours"]))
    days_left = (date - now).total_seconds() / 86400
    if days_left <= float(cfg["urgent_within_days"]):
        return timedelta(hours=float(cfg["urgent_interval_hours"]))
    if days_left <= float(cfg["near_within_days"]):
        return timedelta(hours=float(cfg["near_interval_hours"]))
    return timedelta(hours=float(cfg["far_interval_hours"]))


def is_due_for_refresh(
    *,
    status: Optional[str],
    auction_date: Optional[datetime],
    last_verified_at: Optional[datetime],
    now: datetime,
    cfg: dict | None = None,
) -> bool:
    """Open lots only; never-verified lots are always due."""
    if status not in OPEN_STATUSES:
        return False
    date = _aware(auction_date)
    # A sale long past is reconciliation's job, not the refresh budget's.
    if date is not None and date < now - timedelta(days=1):
        return False
    verified = _aware(last_verified_at)
    if verified is None:
        return True
    return now - verified >= refresh_interval(auction_date, now, cfg)


def verification_state(
    *,
    status: Optional[str],
    auction_date: Optional[datetime],
    last_verified_at: Optional[datetime],
    consecutive_misses: int = 0,
    now: datetime,
    cfg: dict | None = None,
) -> str:
    cfg = {**DEFAULT_REFRESH_CFG, **(cfg or {})}
    if consecutive_misses > 0:
        return "missing"
    verified = _aware(last_verified_at)
    if verified is None:
        return "unverified"
    if status in OPEN_STATUSES and now - verified > refresh_interval(
        auction_date, now, cfg
    ):
        return "stale"
    return "verified"


def reconcile_status(
    *,
    status: Optional[str],
    auction_date: Optional[datetime],
    last_verified_at: Optional[datetime],
    now: datetime,
    cfg: dict | None = None,
) -> Optional[str]:
    """
    Return the status reconciliation should set, or None to leave as is.

    An open lot whose sale date passed more than the grace period ago and
    that was not verified at/after the sale date becomes "expired": closed
    with unknown outcome, never presented as an active opportunity.  A lot
    verified after its date with the source still reporting it open (date
    extensions happen) is left alone — the source wins over the calendar.
    """
    cfg = {**DEFAULT_REFRESH_CFG, **(cfg or {})}
    if status not in OPEN_STATUSES:
        return None
    date = _aware(auction_date)
    if date is None:
        return None
    if date >= now - timedelta(hours=float(cfg["expired_grace_hours"])):
        return None
    verified = _aware(last_verified_at)
    if verified is not None and verified >= date:
        return None
    return "expired"


def refresh_priority(
    *,
    auction_date: Optional[datetime],
    base_price: Optional[Decimal],
    favorites_count: int = 0,
    has_appraisal: bool = True,
    now: datetime,
) -> tuple:
    """
    Sort key (ascending = refresh first): watchlisted lots first, then the
    nearest sale, then lots still missing an appraisal, then highest price.
    """
    date = _aware(auction_date)
    days_left = (
        (date - now).total_seconds() / 86400 if date is not None else 10_000.0
    )
    return (
        0 if favorites_count > 0 else 1,
        days_left,
        0 if not has_appraisal else 1,
        -float(base_price or 0),
    )
