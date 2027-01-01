"""
Pydantic v2 API schemas (request / response models).
"""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.geocoding import resolve as _resolve_coordinates


# ─────────────────────────────────────────────────────────────────────────────
#  Shared
# ─────────────────────────────────────────────────────────────────────────────

class OrmModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ─────────────────────────────────────────────────────────────────────────────
#  Property
# ─────────────────────────────────────────────────────────────────────────────

class PropertyOut(OrmModel):
    id: uuid.UUID
    external_id: str
    source: str
    address: Optional[str] = None
    city: Optional[str] = None
    province: Optional[str] = None
    postal_code: Optional[str] = None
    property_type: str
    area_sqm: Optional[Decimal] = None
    floor: Optional[int] = None
    rooms: Optional[int] = None
    market_value_estimate: Optional[Decimal] = None
    description: Optional[str] = None
    extra: Optional[dict] = None
    latitude: Optional[Decimal] = None
    longitude: Optional[Decimal] = None
    # exact = from source; municipality/province = declared centroid
    # fallback (offline, app/core/geocoding.py); None = no position.
    coordinate_precision: Optional[
        Literal["exact", "municipality", "province"]] = None
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def _fill_coordinate_fallback(self) -> "PropertyOut":
        # Serialisation-time enrichment: existing lots get a declared
        # approximate position immediately, no DB migration/backfill and
        # no external geocoding call.  Source coordinates stay exact.
        result = _resolve_coordinates(
            city=self.city, province=self.province,
            latitude=self.latitude, longitude=self.longitude,
            source=self.source,
        )
        if result is not None:
            self.latitude = Decimal(str(result.latitude))
            self.longitude = Decimal(str(result.longitude))
            self.coordinate_precision = result.precision
        return self


# ─────────────────────────────────────────────────────────────────────────────
#  Valuation
# ─────────────────────────────────────────────────────────────────────────────

class ValuationOut(OrmModel):
    id: uuid.UUID
    auction_id: uuid.UUID
    market_value: Optional[Decimal] = None
    purchase_price: Optional[Decimal] = None
    total_acquisition_cost: Optional[Decimal] = None
    net_profit_estimate: Optional[Decimal] = None
    roi_percentage: Optional[Decimal] = None
    payback_years: Optional[Decimal] = None
    assumptions: Optional[dict] = None
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
#  Risk Flag
# ─────────────────────────────────────────────────────────────────────────────

class RiskFlagOut(OrmModel):
    id: uuid.UUID
    flag_type: str
    severity: str
    score_contribution: Optional[Decimal] = None
    description: str
    extra: Optional[dict] = None


# ─────────────────────────────────────────────────────────────────────────────
#  Auction
# ─────────────────────────────────────────────────────────────────────────────

class PriceHistoryOut(OrmModel):
    observed_at: datetime
    base_price: Optional[Decimal] = None
    minimum_bid: Optional[Decimal] = None
    status: Optional[str] = None
    auction_date: Optional[datetime] = None
    change_type: str
    source: str


class AuctionOut(OrmModel):
    id: uuid.UUID
    external_id: str
    source: str
    court: Optional[str] = None
    procedure_number: Optional[str] = None
    auction_type: str
    status: str
    base_price: Optional[Decimal] = None
    minimum_bid: Optional[Decimal] = None
    bid_increment: Optional[Decimal] = None
    deposit_required: Optional[Decimal] = None
    auction_date: Optional[datetime] = None
    auction_deadline: Optional[datetime] = None
    risk_score: Optional[Decimal] = None
    risk_grade: Optional[str] = None
    risk_breakdown: Optional[dict] = None
    risk_evaluated_at: Optional[datetime] = None
    # Data trust: freshness + ribasso summary (see ingestion/freshness.py)
    first_base_price: Optional[Decimal] = None
    price_drop_pct: Optional[Decimal] = None
    price_change_count: int = 0
    last_price_change_at: Optional[datetime] = None
    last_verified_at: Optional[datetime] = None
    verification_state: str = "unverified"
    price_history: list[PriceHistoryOut] = []
    source_url: Optional[str] = None
    property: Optional[PropertyOut] = None
    valuations: list[ValuationOut] = []
    risk_flags: list[RiskFlagOut] = []
    created_at: datetime
    updated_at: datetime


class AuctionListOut(OrmModel):
    id: uuid.UUID
    external_id: str
    court: Optional[str] = None
    auction_type: str
    status: str
    base_price: Optional[Decimal] = None
    minimum_bid: Optional[Decimal] = None
    auction_date: Optional[datetime] = None
    city: Optional[str] = None
    province: Optional[str] = None
    roi_percentage: Optional[Decimal] = None   # from latest valuation


# ─────────────────────────────────────────────────────────────────────────────
#  Analytics
# ─────────────────────────────────────────────────────────────────────────────

class ROICalculationRequest(BaseModel):
    base_price: float = Field(..., gt=0)
    area_sqm: float = Field(..., gt=0)
    market_value: float = Field(default=0.0, ge=0)
    property_type: str = "apartment"
    renovation_level: str = Field(default="medium", pattern="^(light|medium|heavy)$")
    is_primary_residence: bool = False
    # Real annual condo fees, if known (otherwise estimated from config).
    condo_annual_fees: Optional[float] = Field(default=None, ge=0)
    # Override config: does the investor plan to resell within 5 years?
    resale_within_5_years: Optional[bool] = None


class ROICalculationResponse(BaseModel):
    purchase_price: float
    market_value: float
    renovation_cost: float
    legal_cost: float
    tax_cost: float
    notary_cost: float
    total_acquisition_cost: float
    gross_profit: float
    net_profit: float
    roi_percentage: float
    payback_years: float
    condo_arrears: float
    holding_cost: float
    selling_cost: float
    capital_gains_tax: float
    is_viable: bool
    summary: str
    assumptions: dict


# ─────────────────────────────────────────────────────────────────────────────
#  Ingestion
# ─────────────────────────────────────────────────────────────────────────────

class IngestionTriggerRequest(BaseModel):
    source: Literal["pvp", "enrichment", "public", "specialist", "refresh", "reconcile", "all"] = "pvp"
    dry_run: bool = False
    # Run even if the previous run was stopped by an HTTP 403 from the source.
    force: bool = False


class IngestionStatusResponse(BaseModel):
    run_id: str
    status: str
    pages_fetched: int
    records_found: int
    records_inserted: int
    records_updated: int
    errors_count: int
    requests_made: int


# ─────────────────────────────────────────────────────────────────────────────
#  Pagination wrapper
# ─────────────────────────────────────────────────────────────────────────────

class PaginatedResponse(BaseModel):
    items: list
    total: int
    page: int
    page_size: int
    has_next: bool
