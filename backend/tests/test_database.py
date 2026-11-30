"""
Database and ORM Repositories Test Suite (Milestone 7)
======================================================
Tests all SQLAlchemy 2.0 models, async sessions, and CRUD repositories.
"""

import pytest
import uuid
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.db.base import Base
from app.models.user import User
from app.db.repositories.resume_repo import ResumeRepository
from app.db.repositories.job_repo import JobRepository
from app.db.repositories.match_repo import MatchRepository
from app.db.repositories.application_repo import ApplicationRepository
from app.db.repositories.notification_repo import NotificationRepository


# Use an in-memory SQLite async engine for isolated test executions
TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def test_session():
    """Provides an isolated in-memory async database session for tests."""
    engine = create_async_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest.mark.anyio
async def test_database_table_registration(test_session):
    """Verifies that all 7 Phase 2 tables are registered in Base.metadata."""
    table_names = set(Base.metadata.tables.keys())
    expected = {
        "users",
        "resumes",
        "resume_analyses",
        "job_postings",
        "job_matches",
        "applications",
        "notifications",
    }
    missing = expected - table_names
    assert not missing, f"Missing expected database tables: {missing}"


@pytest.mark.anyio
async def test_user_creation_and_query(test_session):
    """Tests creating and querying a User model."""
    user = User(
        email="candidate.test@example.com",
        full_name="Charan Test",
        preferences_json={"target_roles": ["AI Engineer", "ML Engineer"], "remote_only": True},
    )
    test_session.add(user)
    await test_session.commit()

    assert user.id is not None
    assert user.created_at is not None
    assert user.is_active is True
    assert user.preferences_json["remote_only"] is True


@pytest.mark.anyio
async def test_resume_repository_crud_and_analysis_upsert(test_session):
    """Tests saving resumes and ATS analyses via ResumeRepository."""
    repo = ResumeRepository(test_session)
    resume_id = str(uuid.uuid4())

    # 1. Create resume record
    record = await repo.create_resume(
        resume_id=resume_id,
        filename="test_charan.pdf",
        stored_filepath="/storage/resumes/test.pdf",
        file_hash="abc123hash",
        file_size_bytes=45000,
        mime_type="application/pdf",
        cleaned_text="Charan Mareddy AI Engineer Python PyTorch",
        structured_data={"name": "Charan", "skills": ["Python", "PyTorch"]},
    )
    await test_session.commit()

    fetched = await repo.get_by_id(resume_id)
    assert fetched is not None
    assert fetched.filename == "test_charan.pdf"
    assert fetched.structured_data["name"] == "Charan"

    # Query by hash
    fetched_by_hash = await repo.get_by_hash("abc123hash")
    assert fetched_by_hash is not None
    assert fetched_by_hash.id == resume_id

    # 2. Save analysis
    analysis = await repo.save_analysis(
        resume_id=resume_id,
        overall_score=85.5,
        readiness_level="High ATS Readiness",
        category_breakdown={"parsing": 100.0, "skills": 85.0},
        summary_strengths=["Strong action verbs"],
        summary_weaknesses=["Add more quantified metrics"],
        recommendations=[{"category": "Experience", "improvement": "Quantify outcomes"}],
    )
    await test_session.commit()

    assert analysis.overall_ats_score == 85.5
    assert analysis.readiness_level == "High ATS Readiness"

    # 3. Upsert analysis check
    updated = await repo.save_analysis(
        resume_id=resume_id,
        overall_score=92.0,
        readiness_level="Exceptional ATS Readiness",
        category_breakdown={"parsing": 100.0, "skills": 95.0},
        summary_strengths=["Exceptional project evidence"],
        summary_weaknesses=[],
        recommendations=[],
    )
    await test_session.commit()

    assert updated.overall_ats_score == 92.0
    fetched_analysis = await repo.get_analysis(resume_id)
    assert fetched_analysis.overall_ats_score == 92.0


@pytest.mark.anyio
async def test_job_and_match_repository(test_session):
    """Tests creating job postings and linking match evaluation records."""
    job_repo = JobRepository(test_session)
    match_repo = MatchRepository(test_session)
    resume_repo = ResumeRepository(test_session)

    # 1. Create resume and job
    resume_id = str(uuid.uuid4())
    await resume_repo.create_resume(
        resume_id=resume_id,
        filename="ai_dev.pdf",
        stored_filepath="/path/ai_dev.pdf",
        file_hash="hash_ai_dev",
        file_size_bytes=30000,
        mime_type="application/pdf",
        cleaned_text="AI Developer Python PyTorch",
        structured_data={"skills": ["Python", "PyTorch"]},
    )

    job = await job_repo.create_job(
        title="AI Engineer",
        company="NextGen AI",
        description="Looking for an AI engineer experienced with Python and PyTorch.",
        requirements_json={"mandatory": ["Python", "PyTorch"]},
        is_remote=True,
        source="adzuna",
        external_id="adz_1001",
        posting_url="https://jobs.example.com/ai-engineer",
    )
    await test_session.commit()

    assert job.id is not None
    assert job.active is True

    # 2. Save match
    match_record = await match_repo.save_match(
        resume_id=resume_id,
        job_id=job.id,
        overall_score=88.0,
        match_tier="Good Match",
        mandatory_rate=100.0,
        preferred_rate=80.0,
        matched_skills=[{"skill": "Python"}, {"skill": "PyTorch"}],
        partially_matched_skills=[],
        missing_skills=[],
        tailoring_recommendations=["Highlight PyTorch latency optimizations"],
    )
    await test_session.commit()

    assert match_record.id is not None
    assert match_record.overall_match_score == 88.0

    # 3. Retrieve match
    fetched_match = await match_repo.get_by_resume_and_job(resume_id, job.id)
    assert fetched_match is not None
    assert fetched_match.match_tier == "Good Match"

    matches = await match_repo.list_matches_for_resume(resume_id, min_score=70.0)
    assert len(matches) == 1


@pytest.mark.anyio
async def test_application_lifecycle_and_approval_gate(test_session):
    """Tests ApplicationRecord state machine and cryptographic approval token validation."""
    app_repo = ApplicationRepository(test_session)
    job_repo = JobRepository(test_session)
    resume_repo = ResumeRepository(test_session)

    resume_id = str(uuid.uuid4())
    await resume_repo.create_resume(
        resume_id=resume_id,
        filename="res.pdf",
        stored_filepath="/res.pdf",
        file_hash="h1",
        file_size_bytes=1000,
        mime_type="application/pdf",
        cleaned_text="text",
        structured_data={},
    )
    job = await job_repo.create_job(
        title="Software Engineer",
        company="CloudCorp",
        description="Software development position",
        requirements_json={},
    )
    await test_session.commit()

    # 1. Create Draft
    app = await app_repo.create_draft(
        job_id=job.id,
        resume_id=resume_id,
        tailored_resume="Tailored content specifically matching CloudCorp requirements.",
        cover_letter="Dear Hiring Team at CloudCorp...",
    )
    await test_session.commit()

    assert app.status == "DRAFT"
    assert len(app.audit_log_json) == 1
    assert app.audit_log_json[0]["event"] == "application_drafted"

    # 2. Request Human Approval (pauses at checkpoint)
    token = await app_repo.request_human_approval(app.id)
    await test_session.commit()

    assert app.status == "AWAITING_APPROVAL"
    assert app.approval_token == token
    assert token.startswith("appr_")

    # 3. Reject invalid token
    with pytest.raises(ValueError, match="Invalid approval token"):
        await app_repo.approve_application(app.id, "wrong_token_123")

    # 4. Approve with valid token
    approved = await app_repo.approve_application(app.id, token)
    await test_session.commit()

    assert approved.status == "APPROVED"
    assert approved.approved_at is not None
    assert any(log["event"] == "application_approved_by_user" for log in approved.audit_log_json)


@pytest.mark.anyio
async def test_notification_repository(test_session):
    """Tests notification creation, listing, and delivery state transitions."""
    notif_repo = NotificationRepository(test_session)

    notif = await notif_repo.create_notification(
        title="High Match Job Alert",
        message="A new AI Engineer position at NextGen AI matches your profile at 88%!",
        channel="in_app",
    )
    await test_session.commit()

    assert notif.status == "PENDING"
    assert notif.title == "High Match Job Alert"

    pending = await notif_repo.list_pending()
    assert len(pending) >= 1

    # Mark as sent
    sent = await notif_repo.mark_as_sent(notif.id)
    await test_session.commit()

    assert sent.status == "SENT"
    assert sent.sent_at is not None
