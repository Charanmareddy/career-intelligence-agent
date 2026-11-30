"""
Milestone 9: LangGraph Multi-Agent Architecture Test Suite
==========================================================
Tests the autonomous multi-agent system:
1. Job Discovery & Compatibility Agent Node
2. Application Preparation Agent Node (anti-hallucination document drafting)
3. Submission Gate Node (human-in-the-loop validation)
4. End-to-end LangGraph state machine with pause at human approval gate and resume
"""

import uuid
import pytest
from app.db.base import Base
from app.db.session import init_db, get_db_context
from app.db.repositories.resume_repo import ResumeRepository
from app.db.repositories.job_repo import JobRepository

from app.agents.state import create_initial_state
from app.agents.job_discovery_agent import job_discovery_node
from app.agents.application_agent import application_prep_node, submission_gate_node
from app.agents.graph import build_career_agent_graph


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
async def setup_test_db():
    """Ensure database schema is created and initialized before tests."""
    await init_db()
    yield


@pytest.fixture
async def sample_resume_and_job():
    """Seeds a candidate resume and job posting in the test database."""
    resume_id = f"test_res_{uuid.uuid4().hex[:8]}"
    structured_resume = {
        "contact_info": {
            "name": "Dev Sharma",
            "email": "dev.sharma@example.com",
            "phone": "+91-9876543210",
            "location": "Bengaluru, India",
            "linkedin": "linkedin.com/in/devsharma",
            "github": "github.com/devsharma",
        },
        "total_experience_years": 2.0,
        "skills": {
            "technical_skills": ["Python", "FastAPI", "PostgreSQL", "Docker"],
            "ai_tools": ["LLMs", "LangChain", "Vector Databases", "Prompt Engineering"],
            "languages": ["Python", "SQL"],
            "frameworks": ["FastAPI", "Streamlit"],
            "tools_and_platforms": ["Git", "Docker", "Linux"],
        },
        "work_experience": [
            {
                "job_title": "AI Engineer",
                "company": "Cognitive AI Labs",
                "duration": "2023 - Present",
                "responsibilities": ["Designed LangGraph agentic workflows and LLM evaluation gates."],
            }
        ],
        "projects": [
            {
                "name": "Career Intelligence Platform",
                "technologies": ["Python", "LangChain", "FastAPI"],
                "description": "Engineered ATS resume scoring and job matching engine.",
                "outcomes": ["Achieved 95% evaluation accuracy."],
            }
        ],
        "education": [
            {
                "degree": "B.Tech in Artificial Intelligence",
                "institution": "Apex Institute of Technology",
                "graduation_year": "2023",
            }
        ],
    }

    async with get_db_context() as session:
        r_repo = ResumeRepository(session)
        j_repo = JobRepository(session)

        await r_repo.create_resume(
            resume_id=resume_id,
            filename="dev_sharma.pdf",
            stored_filepath="/resumes/dev.pdf",
            file_hash=f"hash_{uuid.uuid4().hex}",
            file_size_bytes=1024,
            mime_type="application/pdf",
            cleaned_text="Dev Sharma AI Engineer Python FastAPI",
            structured_data=structured_resume,
        )

        job = await j_repo.create_job(
            title="AI Engineer",
            company="Neural Dynamics",
            description="Seeking an AI Engineer skilled in Python, LLMs, and LangChain.",
            requirements_json={
                "mandatory_skills": ["Python", "LLMs", "LangChain"],
                "preferred_skills": ["FastAPI", "Docker"],
                "experience_years": 1.5,
            },
            location="Remote",
            is_remote=True,
        )

        return resume_id, job.id


@pytest.mark.anyio
async def test_job_discovery_node(sample_resume_and_job):
    """Verifies that job discovery node queries MCP, evaluates match scores, and ranks jobs."""
    resume_id, _ = sample_resume_and_job
    state = create_initial_state(
        resume_id=resume_id,
        target_role="AI Engineer",
        preferences={"location": "Remote", "limit": 3},
    )

    result = await job_discovery_node(state)

    assert "discovered_jobs" in result
    assert "top_matches" in result
    assert len(result["top_matches"]) > 0

    top_match = result["top_matches"][0]
    assert "overall_match_score" in top_match
    assert top_match["overall_match_score"] >= 60.0
    assert result["selected_job_id"] is not None
    assert result["current_step"] == "JOBS_DISCOVERED"


@pytest.mark.anyio
async def test_application_prep_node(sample_resume_and_job):
    """Verifies that application prep node produces grounded documents and halts at approval gate."""
    resume_id, job_id = sample_resume_and_job
    state = create_initial_state(
        resume_id=resume_id,
        selected_job_id=job_id,
    )

    result = await application_prep_node(state)

    assert result["current_step"] == "APPLICATION_DRAFTED"
    assert result["workflow_status"] == "AWAITING_APPROVAL"
    assert result["application_id"] is not None
    assert result["approval_token"].startswith("appr_")

    # Anti-hallucination verification
    tailored_md = result["tailored_resume_markdown"]
    assert "Dev Sharma" in tailored_md
    assert "Cognitive AI Labs" in tailored_md
    assert "Career Intelligence Platform" in tailored_md


@pytest.mark.anyio
async def test_submission_gate_node_rejection_and_acceptance(sample_resume_and_job):
    """Verifies that submission gate strictly rejects unapproved runs and accepts valid token."""
    resume_id, job_id = sample_resume_and_job

    # 1. Draft the application
    prep_state = create_initial_state(resume_id=resume_id, selected_job_id=job_id)
    prep_res = await application_prep_node(prep_state)
    app_id = prep_res["application_id"]
    valid_token = prep_res["approval_token"]

    # 2. Case: is_approved = False -> Halts at gate
    unapproved_state = dict(prep_res)
    unapproved_state["is_approved"] = False
    unapproved_state["application_id"] = app_id
    gate_res_unapproved = await submission_gate_node(unapproved_state)
    assert gate_res_unapproved["workflow_status"] == "AWAITING_APPROVAL"
    assert "confirmation_receipt" not in gate_res_unapproved

    # 3. Case: is_approved = True with forged token -> Rejected
    forged_state = dict(prep_res)
    forged_state["is_approved"] = True
    forged_state["application_id"] = app_id
    forged_state["approval_token"] = "appr_invalid_token"
    gate_res_forged = await submission_gate_node(forged_state)
    assert gate_res_forged["current_step"] == "SUBMISSION_REJECTED"

    # 4. Case: is_approved = True with valid token -> Submitted successfully!
    approved_state = dict(prep_res)
    approved_state["is_approved"] = True
    approved_state["application_id"] = app_id
    approved_state["approval_token"] = valid_token
    gate_res_approved = await submission_gate_node(approved_state)
    assert gate_res_approved["workflow_status"] == "COMPLETED"
    assert gate_res_approved["current_step"] == "SUBMITTED"
    assert gate_res_approved["confirmation_receipt"].startswith("REC-")


@pytest.mark.anyio
async def test_full_multi_agent_graph_execution(sample_resume_and_job):
    """
    End-to-End LangGraph multi-agent test:
    - Phase 1: Executes until pausing at AWAITING_APPROVAL human gate.
    - Phase 2: Human provides approval token and graph runs to COMPLETED.
    """
    resume_id, _ = sample_resume_and_job
    graph = build_career_agent_graph()

    thread_id = f"thread_{uuid.uuid4().hex[:8]}"
    config = {"configurable": {"thread_id": thread_id}}

    initial_state = create_initial_state(
        resume_id=resume_id,
        target_role="AI Engineer",
        preferences={"location": "Remote", "limit": 2},
    )

    # 1. Run graph — must pause at human approval gate
    state_after_run_1 = await graph.ainvoke(initial_state, config=config)

    assert state_after_run_1["workflow_status"] == "AWAITING_APPROVAL"
    assert state_after_run_1["application_id"] is not None
    approval_token = state_after_run_1["approval_token"]
    assert approval_token is not None

    # 2. Simulate User reviewing documents and clicking "Approve Application"
    approval_update = {
        "is_approved": True,
        "approval_token": approval_token,
    }

    # 3. Resume graph execution with the approved state
    state_after_run_2 = await graph.ainvoke(approval_update, config=config)

    assert state_after_run_2["workflow_status"] == "COMPLETED"
    assert state_after_run_2["current_step"] == "SUBMITTED"
    assert state_after_run_2["confirmation_receipt"] is not None
    assert state_after_run_2["confirmation_receipt"].startswith("REC-")
