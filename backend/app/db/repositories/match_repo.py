"""
Job Match Database Repository
=============================
Handles persistence and retrieval of job match evaluations.
"""

from typing import Optional, List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.match import JobMatchRecord


class MatchRepository:
    """Repository for managing JobMatchRecord entities."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def save_match(
        self,
        resume_id: str,
        job_id: str,
        overall_score: float,
        match_tier: str,
        mandatory_rate: float,
        preferred_rate: float,
        matched_skills: list,
        partially_matched_skills: list,
        missing_skills: list,
        tailoring_recommendations: list,
        user_id: Optional[str] = None,
    ) -> JobMatchRecord:
        record = JobMatchRecord(
            user_id=user_id,
            resume_id=resume_id,
            job_id=job_id,
            overall_match_score=overall_score,
            match_tier=match_tier,
            mandatory_skills_match_rate=mandatory_rate,
            preferred_skills_match_rate=preferred_rate,
            matched_skills_json=matched_skills,
            partially_matched_skills_json=partially_matched_skills,
            missing_skills_json=missing_skills,
            tailoring_recommendations_json=tailoring_recommendations,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def get_by_resume_and_job(self, resume_id: str, job_id: str) -> Optional[JobMatchRecord]:
        stmt = select(JobMatchRecord).where(
            JobMatchRecord.resume_id == resume_id,
            JobMatchRecord.job_id == job_id
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_matches_for_resume(self, resume_id: str, min_score: float = 0.0) -> List[JobMatchRecord]:
        stmt = (
            select(JobMatchRecord)
            .where(JobMatchRecord.resume_id == resume_id, JobMatchRecord.overall_match_score >= min_score)
            .order_by(JobMatchRecord.overall_match_score.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
