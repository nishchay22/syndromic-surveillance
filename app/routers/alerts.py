"""
Router: query anomaly alerts.

GET /api/v1/alerts
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db
from app.models import AnomalyAlert
from app.schemas import AlertListResponse, AnomalyAlertOut

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Alerts"])


@router.get(
    "/alerts",
    response_model=AlertListResponse,
    summary="List recent anomaly alerts",
    description=(
        "Retrieve the most recent anomaly / epidemic alerts, optionally "
        "filtered by ``location_id``.  Results are ordered newest-first."
    ),
)
async def list_alerts(
    location_id: str | None = Query(
        default=None,
        max_length=64,
        description="Filter alerts to a specific facility/region.",
    ),
    limit: int = Query(
        default=50,
        ge=1,
        le=500,
        description="Maximum number of alerts to return.",
    ),
    offset: int = Query(
        default=0,
        ge=0,
        description="Number of alerts to skip (for pagination).",
    ),
    db: AsyncSession = Depends(get_db),
) -> AlertListResponse:
    """Fetch anomaly alerts, newest first.

    Parameters
    ----------
    location_id:
        Optional filter by reporting location.
    limit:
        Page size (1–500).
    offset:
        Pagination offset.
    db:
        Async database session.

    Returns
    -------
    AlertListResponse
        Paginated list of ``AnomalyAlertOut`` objects with a total count.
    """
    # ── Build the WHERE clause ───────────────────────────────────────────
    base = select(AnomalyAlert)
    count_q = select(func.count()).select_from(AnomalyAlert)

    if location_id is not None:
        base = base.where(AnomalyAlert.location_id == location_id)
        count_q = count_q.where(AnomalyAlert.location_id == location_id)

    # ── Total count (for pagination metadata) ────────────────────────────
    total: int = (await db.execute(count_q)).scalar_one()

    # ── Fetch the page ───────────────────────────────────────────────────
    stmt = (
        base.order_by(AnomalyAlert.timestamp.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await db.execute(stmt)).scalars().all()

    logger.debug(
        "Returning %d/%d alerts (location_id=%s)", len(rows), total, location_id
    )

    return AlertListResponse(
        total=total,
        alerts=[AnomalyAlertOut.model_validate(r) for r in rows],
    )
