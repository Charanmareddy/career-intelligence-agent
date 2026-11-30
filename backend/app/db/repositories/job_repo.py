"""
Job Posting Database Repository
===============================
Handles CRUD operations for discovered and manual job postings.
"""

from typing import Optional, List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.job import JobPosting


class JobRepository:
    """Repository for managing JobPosting entities."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_job(
        self,
        title: str,
        company: str,
        description: str,
        requirements_json: dict,
        location: str = "Remote / Unspecified",
        is_remote: bool = False,
        source: str = "manual",
        external_id: Optional[str] = None,
        posting_url: Optional[str] = None,
    ) -> JobPosting:
        job = JobPosting(
            title=title,
            company=company,
            location=location,
            is_remote=is_remote,
            description=description,
            requirements_json=requirements_json,
            source=source,
            external_id=external_id,
            posting_url=posting_url,
        )
        self.session.add(job)
        await self.session.flush()
        return job

    async def get_by_id(self, job_id: str) -> Optional[JobPosting]:
        stmt = select(JobPosting).where(JobPosting.id == job_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_active_jobs(self, limit: int = 50) -> List[JobPosting]:
        stmt = select(JobPosting).where(JobPosting.active == True).limit(limit)  # noqa: E712
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_by_external_id(self, source: str, external_id: str) -> Optional[JobPosting]:
        stmt = select(JobPosting).where(
            JobPosting.source == source,
            JobPosting.external_id == external_id
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()
