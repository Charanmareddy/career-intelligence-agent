"""
Notification Database Repository
=================================
Manages alert and notification persistence across in-app and email channels.
"""

from typing import Optional, List
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.notification import NotificationRecord


class NotificationRepository:
    """Repository for managing NotificationRecord entities."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_notification(
        self,
        title: str,
        message: str,
        channel: str = "in_app",
        user_id: Optional[str] = None,
    ) -> NotificationRecord:
        record = NotificationRecord(
            user_id=user_id,
            channel=channel,
            title=title,
            message=message,
            status="PENDING",
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def mark_as_sent(self, notification_id: str) -> NotificationRecord:
        stmt = select(NotificationRecord).where(NotificationRecord.id == notification_id)
        record = (await self.session.execute(stmt)).scalars().first()
        if not record:
            raise ValueError(f"Notification {notification_id} not found.")
        record.status = "SENT"
        record.sent_at = datetime.now(timezone.utc)
        await self.session.flush()
        return record

    async def list_pending(self, limit: int = 50) -> List[NotificationRecord]:
        stmt = (
            select(NotificationRecord)
            .where(NotificationRecord.status == "PENDING")
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_user_notifications(self, user_id: Optional[str] = None, limit: int = 20) -> List[NotificationRecord]:
        stmt = select(NotificationRecord)
        if user_id is not None:
            stmt = stmt.where(NotificationRecord.user_id == user_id)
        stmt = stmt.order_by(NotificationRecord.created_at.desc()).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
