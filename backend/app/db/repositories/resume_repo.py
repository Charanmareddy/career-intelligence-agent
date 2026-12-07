"""
Resume and Analysis Database Repository
=======================================
Handles CRUD operations for resumes and ATS readiness analyses.
"""

from typing import Optional, List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.resume import ResumeRecord
from app.models.analysis import ResumeAnalysisRecord


class ResumeRepository:
    """Repository for managing ResumeRecord and ResumeAnalysisRecord entities."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_resume(
        self,
        resume_id: str,
        filename: str,
        stored_filepath: str,
        file_hash: str,
        file_size_bytes: int,
        mime_type: str,
        cleaned_text: str,
        structured_data: dict,
        user_id: Optional[str] = None,
    ) -> ResumeRecord:
        record = ResumeRecord(
            id=resume_id,
            user_id=user_id,
            filename=filename,
            stored_filepath=stored_filepath,
            file_hash=file_hash,
            file_size_bytes=file_size_bytes,
            mime_type=mime_type,
            cleaned_text=cleaned_text,
            structured_data=structured_data,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def get_by_id(self, resume_id: str) -> Optional[ResumeRecord]:
        stmt = select(ResumeRecord).where(ResumeRecord.id == resume_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_by_hash(self, file_hash: str) -> Optional[ResumeRecord]:
        stmt = select(ResumeRecord).where(ResumeRecord.file_hash == file_hash)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_resumes(self, limit: int = 50) -> List[ResumeRecord]:
        stmt = select(ResumeRecord).order_by(ResumeRecord.created_at.desc()).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_structured_data(self, resume_id: str, structured_data: dict) -> Optional[ResumeRecord]:
        record = await self.get_by_id(resume_id)
        if not record:
            return None
        record.structured_data = structured_data
        await self.session.flush()
        return record

    async def save_analysis(
        self,
        resume_id: str,
        overall_score: float,
        readiness_level: str,
        category_breakdown: dict,
        summary_strengths: list,
        summary_weaknesses: list,
        recommendations: list,
    ) -> ResumeAnalysisRecord:
        # Upsert: check if analysis already exists
        stmt = select(ResumeAnalysisRecord).where(ResumeAnalysisRecord.resume_id == resume_id)
        existing = (await self.session.execute(stmt)).scalars().first()

        if existing:
            existing.overall_ats_score = overall_score
            existing.readiness_level = readiness_level
            existing.category_breakdown = category_breakdown
            existing.summary_strengths = summary_strengths
            existing.summary_weaknesses = summary_weaknesses
            existing.recommendations = recommendations
            await self.session.flush()
            return existing

        record = ResumeAnalysisRecord(
            resume_id=resume_id,
            overall_ats_score=overall_score,
            readiness_level=readiness_level,
            category_breakdown=category_breakdown,
            summary_strengths=summary_strengths,
            summary_weaknesses=summary_weaknesses,
            recommendations=recommendations,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def get_analysis(self, resume_id: str) -> Optional[ResumeAnalysisRecord]:
        stmt = select(ResumeAnalysisRecord).where(ResumeAnalysisRecord.resume_id == resume_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()
