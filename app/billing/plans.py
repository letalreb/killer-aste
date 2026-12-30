"""
Subscription plan catalog — the single source of truth for pricing/gating.

Prices from the 2026-12-30 product plan (annual = 10 monthly payments).
``None`` in a feature means unlimited. Trust is never gated: source,
freshness, disclaimer and score limits stay visible on every plan; gating
applies to depth (reports, export, alerts, pipeline, quotas).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

PLAN_ORDER = ["free", "scout", "investor", "pro_team"]


@dataclass(frozen=True)
class Plan:
    code: str
    name: str
    tagline: str
    price_monthly_eur: int
    price_annual_eur: int
    features: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "name": self.name,
            "tagline": self.tagline,
            "price_monthly_eur": self.price_monthly_eur,
            "price_annual_eur": self.price_annual_eur,
            "features": dict(self.features),
        }


PLANS: dict[str, Plan] = {
    "free": Plan(
        code="free",
        name="Free Radar",
        tagline="Le prime opportunità sotto mercato, ogni settimana.",
        price_monthly_eur=0,
        price_annual_eur=0,
        features={
            "max_provinces": 1,
            "reports_per_month": 3,
            "alerts": "basic",
            "export_csv": False,
            "pipeline": False,
            "max_favorites": 3,
            "nl_search_per_month": 10,
            "seats": 1,
        },
    ),
    "scout": Plan(
        code="scout",
        name="Scout",
        tagline="Ranking completo e alert giornalieri sulle tue province.",
        price_monthly_eur=19,
        price_annual_eur=190,
        features={
            "max_provinces": 3,
            "reports_per_month": 20,
            "alerts": "daily",
            "export_csv": False,
            "pipeline": False,
            "max_favorites": 50,
            "nl_search_per_month": 100,
            "seats": 1,
        },
    ),
    "investor": Plan(
        code="investor",
        name="Investor",
        tagline="Alert in tempo reale per soglia, prezzo massimo e scenari.",
        price_monthly_eur=49,
        price_annual_eur=490,
        features={
            "max_provinces": 10,
            "reports_per_month": None,
            "alerts": "realtime",
            "export_csv": True,
            "pipeline": True,
            "max_favorites": 500,
            "nl_search_per_month": 1000,
            "seats": 1,
        },
    ),
    "pro_team": Plan(
        code="pro_team",
        name="Pro Team",
        tagline="Workspace di squadra, report brandizzabili e API.",
        price_monthly_eur=119,
        price_annual_eur=1190,
        features={
            "max_provinces": None,
            "reports_per_month": None,
            "alerts": "realtime",
            "export_csv": True,
            "pipeline": True,
            "max_favorites": 1000,
            "nl_search_per_month": 5000,
            "seats": 3,
        },
    ),
}


def get_plan(code: str) -> Plan:
    return PLANS.get(code, PLANS["free"])


def plan_rank(code: str) -> int:
    return PLAN_ORDER.index(code) if code in PLAN_ORDER else 0


def minimum_plan_for(feature: str) -> Optional[str]:
    """Cheapest plan whose feature value is truthy / higher than Free's."""
    free_value = PLANS["free"].features.get(feature)
    for code in PLAN_ORDER[1:]:
        value = PLANS[code].features.get(feature)
        if isinstance(value, bool):
            if value and not free_value:
                return code
        elif value is None and free_value is not None:
            return code
        elif (
            isinstance(value, (int, float))
            and isinstance(free_value, (int, float))
            and value > free_value
        ):
            return code
        elif isinstance(value, str) and value != free_value:
            return code
    return None
