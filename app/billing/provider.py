"""
Billing provider abstraction (Stripe-ready, no real keys in the repo).

Providers:
- ``none``   checkout disabled (default): endpoints answer 501 structured.
- ``fake``   deterministic local provider for development/tests. Its webhook
             accepts the same normalised event shape, only when explicitly
             enabled via BILLING_PROVIDER=fake.
- ``stripe`` creates a Stripe Checkout Session via the REST API using
             STRIPE_SECRET_KEY from the environment and verifies webhook
             signatures with STRIPE_WEBHOOK_SECRET. No SDK dependency.
"""
from __future__ import annotations

import hashlib
import hmac
import time
import uuid
from dataclasses import dataclass
from typing import Optional, Protocol

import httpx

from app.billing.plans import Plan
from app.config.settings import get_settings


class BillingNotConfigured(RuntimeError):
    pass


class WebhookVerificationError(ValueError):
    pass


@dataclass
class CheckoutSession:
    id: str
    url: Optional[str]
    provider: str


class BillingProvider(Protocol):
    name: str

    async def create_checkout(
        self, *, user_id: str, email: str, plan: Plan, interval: str
    ) -> CheckoutSession: ...

    def verify_webhook(self, payload: bytes, headers: dict) -> dict: ...


class NoneProvider:
    name = "none"

    async def create_checkout(self, **kwargs) -> CheckoutSession:
        raise BillingNotConfigured("Billing provider is not configured")

    def verify_webhook(self, payload: bytes, headers: dict) -> dict:
        raise BillingNotConfigured("Billing provider is not configured")


class FakeProvider:
    """Local/test provider. Never enable in production."""

    name = "fake"

    async def create_checkout(
        self, *, user_id: str, email: str, plan: Plan, interval: str
    ) -> CheckoutSession:
        session_id = f"fake_cs_{uuid.uuid4().hex[:16]}"
        return CheckoutSession(
            id=session_id,
            url=f"https://billing.invalid/checkout/{session_id}",
            provider=self.name,
        )

    def verify_webhook(self, payload: bytes, headers: dict) -> dict:
        import json

        return json.loads(payload.decode("utf-8"))


def stripe_checkout_payload(
    *, user_id: str, email: str, plan: Plan, interval: str,
    success_url: str, cancel_url: str,
) -> dict:
    """Pure builder for the Stripe Checkout Session form payload (testable)."""
    amount_eur = plan.price_annual_eur if interval == "annual" else plan.price_monthly_eur
    return {
        "mode": "subscription",
        "customer_email": email,
        "client_reference_id": user_id,
        "success_url": success_url,
        "cancel_url": cancel_url,
        "line_items[0][quantity]": "1",
        "line_items[0][price_data][currency]": "eur",
        "line_items[0][price_data][unit_amount]": str(amount_eur * 100),
        "line_items[0][price_data][recurring][interval]": (
            "year" if interval == "annual" else "month"
        ),
        "line_items[0][price_data][product_data][name]": f"Killer Aste {plan.name}",
        "metadata[user_id]": user_id,
        "metadata[plan_code]": plan.code,
        "subscription_data[metadata][user_id]": user_id,
        "subscription_data[metadata][plan_code]": plan.code,
    }


def verify_stripe_signature(
    payload: bytes, signature_header: str, secret: str, tolerance: int = 300
) -> None:
    """Verify a Stripe-Signature header (t=...,v1=...) per Stripe docs."""
    parts = dict(
        item.split("=", 1) for item in signature_header.split(",") if "=" in item
    )
    timestamp, signature = parts.get("t"), parts.get("v1")
    if not timestamp or not signature:
        raise WebhookVerificationError("Malformed Stripe-Signature header")
    if abs(time.time() - int(timestamp)) > tolerance:
        raise WebhookVerificationError("Stripe webhook timestamp outside tolerance")
    signed = f"{timestamp}.".encode() + payload
    expected = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise WebhookVerificationError("Stripe webhook signature mismatch")


class StripeProvider:
    name = "stripe"

    def __init__(self, secret_key: str, webhook_secret: str, frontend_url: str):
        self._secret_key = secret_key
        self._webhook_secret = webhook_secret
        self._frontend_url = frontend_url.rstrip("/")

    async def create_checkout(
        self, *, user_id: str, email: str, plan: Plan, interval: str
    ) -> CheckoutSession:
        if not self._secret_key:
            raise BillingNotConfigured("STRIPE_SECRET_KEY is not set")
        payload = stripe_checkout_payload(
            user_id=user_id, email=email, plan=plan, interval=interval,
            success_url=f"{self._frontend_url}/?billing=success",
            cancel_url=f"{self._frontend_url}/?billing=cancelled",
        )
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.stripe.com/v1/checkout/sessions",
                data=payload,
                auth=(self._secret_key, ""),
            )
            resp.raise_for_status()
            data = resp.json()
        return CheckoutSession(id=data["id"], url=data.get("url"), provider=self.name)

    def verify_webhook(self, payload: bytes, headers: dict) -> dict:
        import json

        if not self._webhook_secret:
            raise BillingNotConfigured("STRIPE_WEBHOOK_SECRET is not set")
        verify_stripe_signature(
            payload, headers.get("stripe-signature", ""), self._webhook_secret
        )
        return json.loads(payload.decode("utf-8"))


def get_billing_provider() -> BillingProvider:
    settings = get_settings()
    kind = (settings.billing_provider or "none").lower()
    if kind == "fake":
        return FakeProvider()
    if kind == "stripe":
        return StripeProvider(
            settings.stripe_secret_key,
            settings.stripe_webhook_secret,
            settings.frontend_url or "http://localhost:5173",
        )
    return NoneProvider()
