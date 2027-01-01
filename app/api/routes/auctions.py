"""
Auction endpoints.

GET  /auctions                   – paginated list with server-side filters
GET  /auctions/{id}              – full detail with property + ROI + risk flags
GET  /auctions/stats             – status counts
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import AuctionOut
from app.db.database import get_db
from app.api.routes.auth import get_current_db_user
from app.billing.entitlements import ensure_feature
from app.db.models import AuctionStatus, User
from app.db.repository import AuctionRepository

router = APIRouter(prefix="/auctions", tags=["auctions"])

_SORT_VALUES = {"date", "roi", "price", "score"}
_RISK_VALUES = {"all", "low", "medium", "high"}


@router.get("", response_model=list[AuctionOut])
async def list_auctions(
    status: Optional[str] = Query(default="scheduled"),
    province: Optional[str] = Query(default=None, max_length=4),
    city: Optional[str] = Query(default=None, max_length=128),
    min_roi: Optional[float] = Query(default=None, ge=0),
    min_price: Optional[float] = Query(default=None, ge=0),
    max_price: Optional[float] = Query(default=None, ge=0),
    max_risk_grade: Optional[str] = Query(default=None),
    sort_by: str = Query(default="date"),
    days_ahead: Optional[int] = Query(default=180, ge=1, le=3650),
    show_past: bool = Query(default=False),
    origin: Optional[str] = Query(default=None, pattern="^(court|public)$"),
    property_type: Optional[str] = Query(default=None, max_length=32),
    min_rooms: Optional[int] = Query(default=None, ge=0, le=50),
    min_area_sqm: Optional[float] = Query(default=None, ge=0),
    has_elevator: Optional[bool] = Query(default=None),
    has_parking: Optional[bool] = Query(default=None),
    has_garden: Optional[bool] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=200, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[AuctionOut]:
    if sort_by not in _SORT_VALUES:
        raise HTTPException(status_code=400, detail=f"Invalid sort_by: {sort_by}")
    if max_risk_grade and max_risk_grade not in _RISK_VALUES:
        raise HTTPException(status_code=400, detail=f"Invalid max_risk_grade: {max_risk_grade}")

    repo = AuctionRepository(db)
    try:
        auction_status = AuctionStatus(status) if status else AuctionStatus.SCHEDULED
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid status: {status}")

    now = datetime.now(timezone.utc)
    auction_date_from = None if show_past else now
    auction_date_to = (now + timedelta(days=days_ahead)) if (not show_past and days_ahead) else None

    auctions = await repo.list_upcoming(
        status=auction_status,
        province=province,
        city=city,
        min_roi=min_roi,
        min_price=min_price,
        max_price=max_price,
        max_risk_grade=max_risk_grade,
        sort_by=sort_by,
        auction_date_from=auction_date_from,
        auction_date_to=auction_date_to,
        origin=origin,
        property_type=property_type,
        min_rooms=min_rooms,
        min_area_sqm=min_area_sqm,
        has_elevator=has_elevator,
        has_parking=has_parking,
        has_garden=has_garden,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    return [AuctionOut.model_validate(a) for a in auctions]


def _date_window(days_ahead, show_past):
    now = datetime.now(timezone.utc)
    date_from = None if show_past else now
    date_to = (now + timedelta(days=days_ahead)) if (not show_past and days_ahead) else None
    return date_from, date_to


@router.get("/stats/summary")
async def auction_summary(
    status: Optional[str] = Query(default="scheduled"),
    province: Optional[str] = Query(default=None, max_length=4),
    city: Optional[str] = Query(default=None, max_length=128),
    min_roi: Optional[float] = Query(default=None, ge=0),
    min_price: Optional[float] = Query(default=None, ge=0),
    max_price: Optional[float] = Query(default=None, ge=0),
    max_risk_grade: Optional[str] = Query(default=None),
    days_ahead: Optional[int] = Query(default=180, ge=1, le=3650),
    show_past: bool = Query(default=False),
    origin: Optional[str] = Query(default=None, pattern="^(court|public)$"),
    property_type: Optional[str] = Query(default=None, max_length=32),
    min_rooms: Optional[int] = Query(default=None, ge=0, le=50),
    min_area_sqm: Optional[float] = Query(default=None, ge=0),
    has_elevator: Optional[bool] = Query(default=None),
    has_parking: Optional[bool] = Query(default=None),
    has_garden: Optional[bool] = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """KPIs over the whole filtered set (denominator included)."""
    if max_risk_grade and max_risk_grade not in _RISK_VALUES:
        raise HTTPException(status_code=400, detail=f"Invalid max_risk_grade: {max_risk_grade}")
    try:
        auction_status = AuctionStatus(status) if status else AuctionStatus.SCHEDULED
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
    date_from, date_to = _date_window(days_ahead, show_past)
    return await AuctionRepository(db).summary(
        status=auction_status, province=province, city=city, min_roi=min_roi,
        min_price=min_price, max_price=max_price, max_risk_grade=max_risk_grade,
        auction_date_from=date_from, auction_date_to=date_to, origin=origin,
        property_type=property_type, min_rooms=min_rooms,
        min_area_sqm=min_area_sqm, has_elevator=has_elevator,
        has_parking=has_parking, has_garden=has_garden,
    )


@router.get("/stats")
async def auction_stats(db: AsyncSession = Depends(get_db)) -> dict:
    repo = AuctionRepository(db)
    return await repo.count_by_status()



@router.get("/export.csv")
async def export_auctions_csv(
    province: Optional[str] = Query(default=None, max_length=4),
    city: Optional[str] = Query(default=None, max_length=128),
    min_roi: Optional[float] = Query(default=None, ge=0),
    max_price: Optional[float] = Query(default=None, ge=0),
    max_risk_grade: Optional[str] = Query(default=None),
    days_ahead: Optional[int] = Query(default=90, ge=1, le=3650),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_db_user),
) -> PlainTextResponse:
    """CSV export of the filtered shortlist (Investor plan and above)."""
    await ensure_feature(db, user, "export_csv")
    import csv
    import io

    date_from, date_to = _date_window(days_ahead, False)
    auctions = await AuctionRepository(db).list_upcoming(
        province=province, city=city, min_roi=min_roi, max_price=max_price,
        max_risk_grade=max_risk_grade, sort_by="score",
        auction_date_from=date_from, auction_date_to=date_to, limit=1000,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "id", "city", "province", "property_type", "base_price", "minimum_bid",
        "first_base_price", "price_drop_pct", "last_verified_at",
        "verification_state",
        "auction_date", "roi_percentage", "risk_score", "risk_grade", "source_url",
    ])
    for a in auctions:
        prop = a.property
        roi = None
        if a.valuations:
            latest = max(a.valuations, key=lambda v: v.created_at)
            roi = latest.roi_percentage
        writer.writerow([
            a.id, prop.city if prop else "", prop.province if prop else "",
            prop.property_type.value if prop and prop.property_type else "",
            a.base_price, a.minimum_bid,
            a.first_base_price, a.price_drop_pct,
            a.last_verified_at.isoformat() if a.last_verified_at else "",
            a.verification_state,
            a.auction_date.isoformat() if a.auction_date else "",
            roi, a.risk_score, a.risk_grade or "", a.source_url or "",
        ])
    return PlainTextResponse(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=killer-aste-export.csv"},
    )


@router.get("/{auction_id}", response_model=AuctionOut)
async def get_auction(
    auction_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> AuctionOut:
    from sqlalchemy.orm import selectinload
    from sqlalchemy import select
    from app.db.models import Auction

    result = await db.execute(
        select(Auction)
        .options(
            selectinload(Auction.property),
            selectinload(Auction.valuations),
            selectinload(Auction.risk_flags),
            selectinload(Auction.price_history),
        )
        .where(Auction.id == auction_id)
    )
    auction = result.scalar_one_or_none()
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found")
    return AuctionOut.model_validate(auction)
