"""
SQLAlchemy 2.0 ORM models.

Design decisions:
- UUID primary keys (no sequential enumeration via API)
- external_id  = stable identifier from the source portal
- All tables carry created_at / updated_at for incremental sync
- JSONB columns for flexible data that varies per auction type
"""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from enum import Enum as PyEnum
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

_CASCADE = "all, delete-orphan"
_ENUM_VALS = {"values_callable": lambda obj: [e.value for e in obj]}


class Base(DeclarativeBase):
    pass


class PropertyType(str, PyEnum):
    APARTMENT = "apartment"
    VILLA = "villa"
    COMMERCIAL = "commercial"
    LAND = "land"
    INDUSTRIAL = "industrial"
    GARAGE = "garage"
    OTHER = "other"


class AuctionStatus(str, PyEnum):
    SCHEDULED = "scheduled"
    ONGOING = "ongoing"
    COMPLETED = "completed"
    SUSPENDED = "suspended"
    FAILED = "failed"
    CANCELLED = "cancelled"
    # Sale date passed, outcome never verified at the source (see freshness.py)
    EXPIRED = "expired"


class AuctionType(str, PyEnum):
    ASINCRONA_TELEMATICA = "asincrona_telematica"
    SINCRONA_TELEMATICA = "sincrona_telematica"
    MISTA = "mista"
    TRADIZIONALE = "tradizionale"
    SENZA_INCANTO = "senza_incanto"


class RiskSeverity(str, PyEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IngestionStatus(str, PyEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    DRY_RUN = "dry_run"


class UserRole(str, PyEnum):
    STANDARD = "standard"
    PREMIUM = "premium"
    ADMIN = "admin"


class OpportunityType(str, PyEnum):
    PIANO_URBANISTICO = "piano_urbanistico"
    ALIENAZIONE_PUBBLICA = "alienazione_pubblica"
    RIGENERAZIONE_URBANA = "rigenerazione_urbana"
    INVESTIMENTO_INFRASTRUTTURALE = "investimento_infrastrutturale"
    PIANO_RECUPERO = "piano_recupero"
    PNRR_PROGETTO = "pnrr_progetto"
    DISMISSIONE_PUBBLICA = "dismissione_pubblica"
    VALORIZZAZIONE_IMMOBILIARE = "valorizzazione_immobiliare"
    ALTRO = "altro"


class OpportunityStatus(str, PyEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Property(TimestampMixin, Base):
    __tablename__ = "properties"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="pvp")

    address: Mapped[Optional[str]] = mapped_column(Text)
    city: Mapped[Optional[str]] = mapped_column(String(128))
    province: Mapped[Optional[str]] = mapped_column(String(4))
    region: Mapped[Optional[str]] = mapped_column(String(64))
    postal_code: Mapped[Optional[str]] = mapped_column(String(10))
    latitude: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7))

    property_type: Mapped[PropertyType] = mapped_column(
        Enum(PropertyType, **_ENUM_VALS), nullable=False, default=PropertyType.OTHER
    )
    area_sqm: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2))
    floor: Mapped[Optional[int]] = mapped_column(Integer)
    total_floors: Mapped[Optional[int]] = mapped_column(Integer)
    rooms: Mapped[Optional[int]] = mapped_column(Integer)
    bathrooms: Mapped[Optional[int]] = mapped_column(Integer)
    has_elevator: Mapped[Optional[bool]] = mapped_column(Boolean)
    has_parking: Mapped[Optional[bool]] = mapped_column(Boolean)
    has_garden: Mapped[Optional[bool]] = mapped_column(Boolean)
    condition_notes: Mapped[Optional[str]] = mapped_column(Text)

    cadastral_reference: Mapped[Optional[str]] = mapped_column(String(128))
    encumbrances: Mapped[Optional[str]] = mapped_column(Text)

    market_value_estimate: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    description: Mapped[Optional[str]] = mapped_column(Text)
    extra: Mapped[Optional[dict]] = mapped_column(JSONB)

    auctions: Mapped[list["Auction"]] = relationship(
        "Auction", back_populates="property", cascade=_CASCADE
    )
    opportunity_links: Mapped[list["PropertyOpportunityLink"]] = relationship(
        "PropertyOpportunityLink", back_populates="property", cascade=_CASCADE
    )
    enrichment_signals: Mapped[list["EnrichmentSignal"]] = relationship(
        "EnrichmentSignal", back_populates="property", cascade=_CASCADE
    )

    __table_args__ = (
        UniqueConstraint("external_id", "source", name="uq_property_external_source"),
        Index("ix_properties_city", "city"),
        Index("ix_properties_province", "province"),
        Index("ix_properties_type", "property_type"),
        Index("ix_properties_updated_at", "updated_at"),
    )


class Auction(TimestampMixin, Base):
    __tablename__ = "auctions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    property_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("properties.id"), nullable=False
    )
    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="pvp")

    court: Mapped[Optional[str]] = mapped_column(String(256))
    court_code: Mapped[Optional[str]] = mapped_column(String(32))
    procedure_number: Mapped[Optional[str]] = mapped_column(String(64))
    judge: Mapped[Optional[str]] = mapped_column(String(256))
    delegate: Mapped[Optional[str]] = mapped_column(String(256))

    auction_type: Mapped[AuctionType] = mapped_column(
        Enum(AuctionType, **_ENUM_VALS), nullable=False, default=AuctionType.ASINCRONA_TELEMATICA
    )
    status: Mapped[AuctionStatus] = mapped_column(
        Enum(AuctionStatus, **_ENUM_VALS), nullable=False, default=AuctionStatus.SCHEDULED
    )

    base_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    minimum_bid: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    bid_increment: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    deposit_required: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    winning_bid: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))

    auction_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    auction_deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    publication_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    # Persisted risk evaluation (single source of truth for filter/sort/UI).
    # Written by ingestion on every evaluation, together with risk_flags.
    risk_score: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    risk_grade: Mapped[Optional[str]] = mapped_column(String(16))
    risk_breakdown: Mapped[Optional[dict]] = mapped_column(JSONB)
    risk_evaluated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )


    # Data-trust / freshness (see app/ingestion/freshness.py). Written on
    # every source observation; price summary mirrors auction_price_history.
    first_base_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    price_drop_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2))
    price_change_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_price_change_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    verification_state: Mapped[str] = mapped_column(
        String(16), nullable=False, default="unverified"
    )
    consecutive_misses: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    source_url: Mapped[Optional[str]] = mapped_column(Text)
    legal_notes: Mapped[Optional[str]] = mapped_column(Text)
    expert_report_url: Mapped[Optional[str]] = mapped_column(Text)
    extra: Mapped[Optional[dict]] = mapped_column(JSONB)

    property: Mapped["Property"] = relationship("Property", back_populates="auctions")
    valuations: Mapped[list["Valuation"]] = relationship(
        "Valuation", back_populates="auction", cascade=_CASCADE
    )
    risk_flags: Mapped[list["RiskFlag"]] = relationship(
        "RiskFlag", back_populates="auction", cascade=_CASCADE
    )
    price_history: Mapped[list["AuctionPriceHistory"]] = relationship(
        "AuctionPriceHistory", back_populates="auction", cascade=_CASCADE,
        order_by="AuctionPriceHistory.observed_at",
    )

    __table_args__ = (
        UniqueConstraint("external_id", "source", name="uq_auction_external_source"),
        Index("ix_auctions_property_id", "property_id"),
        Index("ix_auctions_status", "status"),
        Index("ix_auctions_auction_date", "auction_date"),
        Index("ix_auctions_court", "court"),
        Index("ix_auctions_updated_at", "updated_at"),
        Index("ix_auctions_status_date", "status", "auction_date"),
        Index("ix_auctions_last_verified", "last_verified_at"),
    )


class AuctionPriceHistory(Base):
    """One row per observed change of price/status/date (ribassi included).

    Written only when something actually changed (plus the initial
    observation), so the table stays small; ``auctions.last_verified_at``
    tracks every observation, changed or not.
    """

    __tablename__ = "auction_price_history"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    auction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auctions.id", ondelete="CASCADE"),
        nullable=False,
    )
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    base_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    minimum_bid: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    status: Mapped[Optional[str]] = mapped_column(String(32))
    auction_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # initial | price_drop | price_increase | price_set | status_change |
    # date_change | missing | reconciled_expired (comma-joined if several)
    change_type: Mapped[str] = mapped_column(String(128), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    extra: Mapped[Optional[dict]] = mapped_column(JSONB)

    auction: Mapped["Auction"] = relationship("Auction", back_populates="price_history")

    __table_args__ = (
        Index("ix_price_history_auction_id", "auction_id"),
        Index("ix_price_history_observed_at", "observed_at"),
    )


class Valuation(TimestampMixin, Base):
    __tablename__ = "valuations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    auction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auctions.id"), nullable=False
    )

    market_value: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    purchase_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))

    estimated_renovation_cost: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    estimated_legal_cost: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    estimated_tax_cost: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    estimated_notary_cost: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    total_acquisition_cost: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))

    gross_profit_estimate: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    net_profit_estimate: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    roi_percentage: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4))
    payback_years: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2))

    methodology: Mapped[str] = mapped_column(String(64), default="standard_v1")
    assumptions: Mapped[Optional[dict]] = mapped_column(JSONB)

    auction: Mapped["Auction"] = relationship("Auction", back_populates="valuations")

    __table_args__ = (
        Index("ix_valuations_auction_id", "auction_id"),
        Index("ix_valuations_roi", "roi_percentage"),
    )


class RiskFlag(TimestampMixin, Base):
    __tablename__ = "risk_flags"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    auction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auctions.id"), nullable=False
    )

    flag_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[RiskSeverity] = mapped_column(
        Enum(RiskSeverity, **_ENUM_VALS), nullable=False, default=RiskSeverity.LOW
    )
    score_contribution: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2))
    description: Mapped[str] = mapped_column(Text, nullable=False)
    extra: Mapped[Optional[dict]] = mapped_column(JSONB)

    auction: Mapped["Auction"] = relationship("Auction", back_populates="risk_flags")

    __table_args__ = (
        Index("ix_risk_flags_auction_id", "auction_id"),
        Index("ix_risk_flags_severity", "severity"),
        Index("ix_risk_flags_type", "flag_type"),
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    google_sub: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(256), nullable=False)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    picture: Mapped[Optional[str]] = mapped_column(Text)

    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, **_ENUM_VALS), nullable=False, default=UserRole.STANDARD
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    max_favorites: Mapped[int] = mapped_column(Integer, nullable=False, default=3)

    preferences: Mapped[Optional[dict]] = mapped_column(JSONB)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    login_audits: Mapped[list["LoginAudit"]] = relationship(
        "LoginAudit", back_populates="user", cascade=_CASCADE
    )

    __table_args__ = (
        Index("ix_users_email", "email"),
        Index("ix_users_role", "role"),
    )


class LoginAudit(Base):
    __tablename__ = "login_audits"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    logged_in_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    ip_address: Mapped[Optional[str]] = mapped_column(String(64))
    user_agent: Mapped[Optional[str]] = mapped_column(Text)
    extra: Mapped[Optional[dict]] = mapped_column(JSONB)

    user: Mapped["User"] = relationship("User", back_populates="login_audits")

    __table_args__ = (
        Index("ix_login_audits_user_id", "user_id"),
        Index("ix_login_audits_logged_in_at", "logged_in_at"),
    )


class UserFavorite(Base):
    """Auctions a user bookmarked. The per-user limit (users.max_favorites) is
    enforced server-side in the favorites API."""

    __tablename__ = "user_favorites"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    auction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auctions.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    auction: Mapped["Auction"] = relationship("Auction")

    __table_args__ = (
        UniqueConstraint("user_id", "auction_id", name="uq_user_favorites_user_auction"),
        Index("ix_user_favorites_user_id", "user_id"),
    )


class Subscription(TimestampMixin, Base):
    """A user's paid plan, mirrored from the billing provider via webhook.

    One row per provider subscription; the *current* plan is resolved from
    the latest active/trialing row (see app/billing/entitlements.py).
    """

    __tablename__ = "subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    plan_code: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="none")
    provider_customer_id: Mapped[Optional[str]] = mapped_column(String(128))
    provider_subscription_id: Mapped[Optional[str]] = mapped_column(
        String(128), unique=True
    )
    current_period_end: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    cancel_at_period_end: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    extra: Mapped[Optional[dict]] = mapped_column(JSONB)

    __table_args__ = (
        Index("ix_subscriptions_user_id", "user_id"),
        Index("ix_subscriptions_status", "status"),
    )


class UsageRecord(Base):
    """Monthly quota counters (e.g. nl_search, reports) per user/feature."""

    __tablename__ = "usage_records"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    feature: Mapped[str] = mapped_column(String(64), nullable=False)
    period: Mapped[str] = mapped_column(String(7), nullable=False)  # YYYY-MM
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id", "feature", "period", name="uq_usage_user_feature_period"
        ),
        Index("ix_usage_records_user_id", "user_id"),
    )


class IngestionLog(Base):
    __tablename__ = "ingestion_log"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    mode: Mapped[str] = mapped_column(String(32), nullable=False)

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    status: Mapped[IngestionStatus] = mapped_column(
        Enum(IngestionStatus, **_ENUM_VALS), nullable=False, default=IngestionStatus.RUNNING
    )

    pages_fetched: Mapped[int] = mapped_column(Integer, default=0)
    records_found: Mapped[int] = mapped_column(Integer, default=0)
    records_inserted: Mapped[int] = mapped_column(Integer, default=0)
    records_updated: Mapped[int] = mapped_column(Integer, default=0)
    errors_count: Mapped[int] = mapped_column(Integer, default=0)
    requests_made: Mapped[int] = mapped_column(Integer, default=0)

    error_detail: Mapped[Optional[str]] = mapped_column(Text)
    extra: Mapped[Optional[dict]] = mapped_column(JSONB)

    __table_args__ = (
        Index("ix_ingestion_log_source", "source"),
        Index("ix_ingestion_log_started_at", "started_at"),
        Index("ix_ingestion_log_status", "status"),
    )


class PublicOpportunity(TimestampMixin, Base):
    """Public investment opportunity discovered from municipal or government sources."""
    __tablename__ = "public_opportunities"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    opportunity_type: Mapped[OpportunityType] = mapped_column(
        Enum(OpportunityType, **_ENUM_VALS), nullable=False, default=OpportunityType.ALTRO
    )
    status: Mapped[OpportunityStatus] = mapped_column(
        Enum(OpportunityStatus, **_ENUM_VALS), nullable=False, default=OpportunityStatus.ACTIVE
    )
    source: Mapped[Optional[str]] = mapped_column(String(256))
    source_url: Mapped[Optional[str]] = mapped_column(Text)
    province: Mapped[Optional[str]] = mapped_column(String(4))
    city: Mapped[Optional[str]] = mapped_column(String(128))
    latitude: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7))
    description: Mapped[Optional[str]] = mapped_column(Text)
    budget_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    expected_completion: Mapped[Optional[str]] = mapped_column(String(64))
    document_url: Mapped[Optional[str]] = mapped_column(Text)
    raw_text: Mapped[Optional[str]] = mapped_column(Text)
    extra: Mapped[Optional[dict]] = mapped_column(JSONB)

    property_links: Mapped[list["PropertyOpportunityLink"]] = relationship(
        "PropertyOpportunityLink", back_populates="opportunity", cascade=_CASCADE
    )

    __table_args__ = (
        Index("ix_pub_opp_province", "province"),
        Index("ix_pub_opp_city", "city"),
        Index("ix_pub_opp_type", "opportunity_type"),
        Index("ix_pub_opp_status", "status"),
    )


class PropertyOpportunityLink(Base):
    """Many-to-many link between a property and a nearby public opportunity."""
    __tablename__ = "property_opportunity_links"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    property_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("properties.id"), nullable=False
    )
    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("public_opportunities.id"), nullable=False
    )
    distance_km: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 3))
    relevance_score: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    extra: Mapped[Optional[dict]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    property: Mapped["Property"] = relationship("Property", back_populates="opportunity_links")
    opportunity: Mapped["PublicOpportunity"] = relationship(
        "PublicOpportunity", back_populates="property_links"
    )

    __table_args__ = (
        UniqueConstraint("property_id", "opportunity_id", name="uq_prop_opp_link"),
        Index("ix_prop_opp_links_property_id", "property_id"),
        Index("ix_prop_opp_links_opportunity_id", "opportunity_id"),
    )


class EnrichmentSignal(TimestampMixin, Base):
    """Enrichment intelligence signal derived from public sources for a property."""
    __tablename__ = "enrichment_signals"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    property_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("properties.id"), nullable=False
    )
    signal_type: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[Optional[str]] = mapped_column(Text)
    confidence: Mapped[Optional[Decimal]] = mapped_column(Numeric(4, 3))
    source: Mapped[Optional[str]] = mapped_column(String(256))
    extra: Mapped[Optional[dict]] = mapped_column(JSONB)

    property: Mapped["Property"] = relationship("Property", back_populates="enrichment_signals")

    __table_args__ = (
        Index("ix_enrichment_signals_property_id", "property_id"),
        Index("ix_enrichment_signals_type", "signal_type"),
    )
