"""
Application Package Database Repository
========================================
Manages application workflows, tailored materials, and human-in-the-loop approvals.
"""

import uuid
from typing import Optional, List
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.application import ApplicationRecord


class ApplicationRepository:
    """Repository for managing ApplicationRecord lifecycle."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_draft(
        self,
        job_id: str,
        resume_id: str,
        user_id: Optional[str] = None,
        tailored_resume: Optional[str] = None,
        cover_letter: Optional[str] = None,
    ) -> ApplicationRecord:
        record = ApplicationRecord(
            user_id=user_id,
            job_id=job_id,
            resume_id=resume_id,
            status="DRAFT",
            tailored_resume_content=tailored_resume,
            cover_letter_content=cover_letter,
            audit_log_json=[{
                "event": "application_drafted",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }],
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def get_by_id(self, application_id: str) -> Optional[ApplicationRecord]:
        stmt = select(ApplicationRecord).where(ApplicationRecord.id == application_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def request_human_approval(self, application_id: str) -> str:
        """Transitions application to AWAITING_APPROVAL and generates a secure one-time approval token."""
        app_record = await self.get_by_id(application_id)
        if not app_record:
            raise ValueError(f"Application {application_id} not found.")

        token = f"appr_{uuid.uuid4().hex}"
        app_record.status = "AWAITING_APPROVAL"
        app_record.approval_token = token
        app_record.audit_log_json = list(app_record.audit_log_json) + [{
            "event": "approval_requested",
            "token": token[:8] + "...",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }]
        await self.session.flush()
        return token

    async def approve_application(self, application_id: str, token: str) -> ApplicationRecord:
        """Validates approval token and approves application."""
        app_record = await self.get_by_id(application_id)
        if not app_record:
            raise ValueError(f"Application {application_id} not found.")
        if app_record.approval_token != token:
            raise ValueError("Invalid approval token.")

        app_record.status = "APPROVED"
        app_record.approved_at = datetime.now(timezone.utc)
        app_record.audit_log_json = list(app_record.audit_log_json) + [{
            "event": "application_approved_by_user",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }]
        await self.session.flush()
        return app_record

    async def reject_application(self, application_id: str, reason: str = "") -> ApplicationRecord:
        """Transitions application to REJECTED when declined by the human reviewer."""
        app_record = await self.get_by_id(application_id)
        if not app_record:
            raise ValueError(f"Application {application_id} not found.")

        app_record.status = "REJECTED"
        app_record.audit_log_json = list(app_record.audit_log_json) + [{
            "event": "application_rejected_by_user",
            "reason": reason or "Declined during human review",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }]
        await self.session.flush()
        return app_record

    async def list_by_status(self, status: str) -> List[ApplicationRecord]:
        stmt = (
            select(ApplicationRecord)
            .where(ApplicationRecord.status == status)
            .order_by(ApplicationRecord.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_all(self, limit: int = 50) -> List[ApplicationRecord]:
        stmt = (
            select(ApplicationRecord)
            .order_by(ApplicationRecord.created_at.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
