"""
AI endpoints.

POST /ai/search/parse – natural-language query -> validated filters + chips.
Quota: nl_search_per_month from the user's plan (402 when spent).
The LLM (when enabled) only interprets; numbers are verified against the
query and all computation stays in deterministic code.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.search import ParsedSearch, parse_search
from app.api.routes.auth import get_current_db_user
from app.billing.entitlements import consume_quota, plan_for_user
from app.db.database import get_db
from app.db.models import User

router = APIRouter(prefix="/ai", tags=["ai"])


class SearchParseRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)


@router.post("/search/parse", response_model=ParsedSearch)
async def parse_natural_language_search(
    body: SearchParseRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_db_user),
) -> ParsedSearch:
    plan, _ = await plan_for_user(db, user)
    await consume_quota(
        db, user, "nl_search", plan.features.get("nl_search_per_month")
    )
    await db.commit()
    return await parse_search(body.query)
