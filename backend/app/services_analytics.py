from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import utcnow
from app.db.models import AnalyticsEvent


async def record_event(
    session: AsyncSession, event_name: str, payload: dict[str, Any] | None = None
) -> None:
    """Persist an analytics event (NFR-010). Payload must not contain raw IP/PII."""
    session.add(
        AnalyticsEvent(
            event_name=event_name,
            payload=payload or {},
            created_at=utcnow(),
        )
    )
