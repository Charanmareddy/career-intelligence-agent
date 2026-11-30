"""
Milestone 8: MCP Tool Servers & Client Manager Test Suite
=========================================================
Tests all 4 Model Context Protocol (MCP 2.x) servers:
1. Job Discovery Server
2. Document Generation Server (with strict anti-hallucination verification)
3. Notification Server
4. Application Integration Server (with human-in-the-loop cryptographic gate)
5. MCP Client Manager & LangChain tool conversions
"""

import os
import json
import uuid
import pytest
from pathlib import Path
from langchain_core.tools import StructuredTool

from app.db.base import Base
from app.db.session import async_engine, get_db_context
from app.db.repositories.resume_repo import ResumeRepository
from app.db.repositories.job_repo import JobRepository
from app.mcp.client_manager import mcp_client_manager


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
async def setup_test_db():
    """Ensure database schema is created before each test."""
    from app.db.session import init_db
    await init_db()
    yield


@pytest.mark.anyio
async def test_mcp_server_registration_and_listing():
    """Verifies that all 4 MCP servers are registered and expose expected tool contracts."""
    tool_map = await mcp_client_manager.list_all_tools()
    
    assert "job_discovery" in tool_map
    assert "document_generation" in tool_map
    assert "notification" in tool_map
    assert "application_integration" in tool_map

    # Check key tools on each server
    assert "search_jobs" in tool_map["job_discovery"]
    assert "get_job_details" in tool_map["job_discovery"]
    assert "generate_tailored_resume" in tool_map["document_generation"]
    assert "generate_cover_letter" in tool_map["document_generation"]
    assert "export_docx" in tool_map["document_generation"]
    assert "send_in_app_notification" in tool_map["notification"]
    assert "send_email_notification" in tool_map["notification"]
    assert "prepare_application_draft" in tool_map["application_integration"]
    assert "submit_application" in tool_map["application_integration"]


@pytest.mark.anyio
async def test_job_discovery_server_search_and_persistence():
    """Tests job search, dynamic provisioning of realistic postings, and database persistence."""
    result = await mcp_client_manager.call_tool(
        "job_discovery",
        "search_jobs",
        {"query": "AI Engineer", "location": "Remote", "limit": 3}
    )

    assert isinstance(result, dict)
    assert result.get("count", 0) > 0
    jobs = result.get("jobs", [])
    assert len(jobs) > 0

    first_job = jobs[0]
    assert "id" in first_job
    assert "title" in first_job
    assert "company" in first_job
    assert "mandatory_skills" in first_job

    # Retrieve job details using get_job_details tool
    details = await mcp_client_manager.call_tool(
        "job_discovery",
        "get_job_details",
        {"job_id": first_job["id"]}
    )
    assert details["id"] == first_job["id"]
    assert details["company"] == first_job["company"]
    assert details["active"] is True


@pytest.mark.anyio
async def test_document_generation_anti_hallucination_and_grounding():
    """
    Verifies that resume tailoring and cover letter generation are strictly grounded
    in candidate's verified structured data and do not hallucinate unverified facts.
    """
    resume_id = f"res_{uuid.uuid4().hex[:8]}"
    verified_data = {
        "contact_info": {
            "name": "Jane Developer",
            "email": "jane.dev@example.com",
            "phone": "+1-555-0199",
            "location": "San Francisco, CA"
        },
        "total_experience_years": 3.0,
        "skills": {
            "technical_skills": ["Python", "FastAPI", "PostgreSQL"],
            "ai_tools": ["LangChain", "LLMs", "Gemini API"],
            "languages": ["Python", "SQL"]
        },
        "work_experience": [
            {
                "job_title": "Software Engineer",
                "company": "Acme Cloud",
                "duration": "2023 - Present",
                "responsibilities": ["Engineered distributed async microservices in Python."]
            }
        ],
        "projects": [
            {
                "name": "Autonomous Career Agent",
                "technologies": ["Python", "FastAPI", "LangChain"],
                "description": "Built multi-agent career intelligence platform with ATS scoring.",
                "outcomes": ["Reduced matching latency by 45%."]
            }
        ],
        "education": [
            {
                "degree": "B.S. in Computer Science",
                "institution": "Tech State University",
                "graduation_year": "2022"
            }
        ]
    }

    async with get_db_context() as session:
        resume_repo = ResumeRepository(session)
        job_repo = JobRepository(session)

        await resume_repo.create_resume(
            resume_id=resume_id,
            filename="jane_resume.pdf",
            stored_filepath="/storage/resumes/jane.pdf",
            file_hash="hash_jane_123",
            file_size_bytes=1024,
            mime_type="application/pdf",
            cleaned_text="Jane Developer Python Engineer",
            structured_data=verified_data,
        )

        job = await job_repo.create_job(
            title="Senior AI Engineer",
            company="Neural Works",
            description="Leading development of LLM solutions in Python.",
            requirements_json={"mandatory_skills": ["Python", "LLMs"], "preferred_skills": ["LangChain"]},
        )
        job_id = job.id

    # 1. Generate Tailored Resume
    tailor_result = await mcp_client_manager.call_tool(
        "document_generation",
        "generate_tailored_resume",
        {"resume_id": resume_id, "job_id": job_id}
    )

    assert tailor_result["status"] == "success"
    assert tailor_result["target_company"] == "Neural Works"
    resume_md = tailor_result["tailored_resume_markdown"]

    # Verify Strict Grounding
    assert "Jane Developer" in resume_md
    assert "Acme Cloud" in resume_md
    assert "Tech State University" in resume_md
    assert "Autonomous Career Agent" in resume_md
    assert "Neural Works" in resume_md

    # 2. Generate Cover Letter
    cover_result = await mcp_client_manager.call_tool(
        "document_generation",
        "generate_cover_letter",
        {"resume_id": resume_id, "job_id": job_id}
    )

    assert cover_result["status"] == "success"
    assert "Neural Works" in cover_result["cover_letter_text"]
    assert "Jane Developer" in cover_result["cover_letter_text"]
    assert "Autonomous Career Agent" in cover_result["cover_letter_text"]


@pytest.mark.anyio
async def test_document_generation_export_docx(tmp_path):
    """Tests compiling markdown content into a valid Word (.docx) document."""
    sample_md = (
        "# Alex Morgan\n"
        "*alex@example.com | San Francisco, CA*\n\n"
        "## Professional Summary\n"
        "Experienced AI Engineer passionate about agentic systems.\n\n"
        "## Core Competencies\n"
        "- **Languages:** Python, TypeScript\n"
        "- **Frameworks:** FastAPI, PyTorch\n"
    )

    filename = f"test_resume_{uuid.uuid4().hex[:6]}.docx"
    export_result = await mcp_client_manager.call_tool(
        "document_generation",
        "export_docx",
        {"content_markdown": sample_md, "output_filename": filename}
    )

    assert export_result["status"] == "exported"
    assert export_result["file_size_bytes"] > 0
    assert os.path.exists(export_result["file_path"])


@pytest.mark.anyio
async def test_notification_server_tools():
    """Tests sending in-app and email notifications via the Notification MCP Server."""
    # In-App Notification
    in_app_res = await mcp_client_manager.call_tool(
        "notification",
        "send_in_app_notification",
        {"title": "High Match Job Found", "message": "A 95% match for AI Engineer was found."}
    )
    assert in_app_res["status"] == "created"
    assert in_app_res["channel"] == "in_app"

    # Email Notification
    email_res = await mcp_client_manager.call_tool(
        "notification",
        "send_email_notification",
        {
            "recipient_email": "candidate@example.com",
            "subject": "New Job Match Alert",
            "body": "Check out your latest job match on the Career Intelligence Platform."
        }
    )
    assert email_res["status"] == "sent"
    assert email_res["channel"] == "email"


@pytest.mark.anyio
async def test_application_integration_strict_human_approval_gate():
    """
    Tests the strict human-in-the-loop security gate:
    Drafts must halt at AWAITING_APPROVAL and require an exact approval token.
    """
    job_id = f"job_{uuid.uuid4().hex[:8]}"
    resume_id = f"res_{uuid.uuid4().hex[:8]}"

    async with get_db_context() as session:
        j_repo = JobRepository(session)
        r_repo = ResumeRepository(session)
        await j_repo.create_job(
            title="AI Systems Architect",
            company="DeepScale AI",
            description="Lead autonomous workflows.",
            requirements_json={"mandatory_skills": ["Python"]},
        )
        await r_repo.create_resume(
            resume_id=resume_id,
            filename="arch_resume.pdf",
            stored_filepath="/resumes/arch.pdf",
            file_hash=f"hash_{uuid.uuid4().hex}",
            file_size_bytes=500,
            mime_type="application/pdf",
            cleaned_text="AI Architect",
            structured_data={"contact_info": {"name": "Senior Architect"}},
        )

    # 1. Prepare Draft Application
    draft_res = await mcp_client_manager.call_tool(
        "application_integration",
        "prepare_application_draft",
        {
            "job_id": job_id,
            "resume_id": resume_id,
            "tailored_resume": "# Tailored Resume",
            "cover_letter": "Dear Hiring Team..."
        }
    )

    assert draft_res["status"] == "AWAITING_APPROVAL"
    app_id = draft_res["application_id"]
    approval_token = draft_res["approval_token"]
    assert approval_token.startswith("appr_")

    # 2. Attempt submission with INVALID token -> Must be rejected!
    invalid_res = await mcp_client_manager.call_tool(
        "application_integration",
        "submit_application",
        {"application_id": app_id, "approval_token": "appr_forged_invalid_token"}
    )
    assert "error" in invalid_res
    assert invalid_res["status"] == "AWAITING_APPROVAL"

    # 3. Submit with VALID token -> Must succeed!
    valid_res = await mcp_client_manager.call_tool(
        "application_integration",
        "submit_application",
        {"application_id": app_id, "approval_token": approval_token}
    )
    assert valid_res["status"] == "SUBMITTED"
    assert "confirmation_receipt" in valid_res
    assert valid_res["confirmation_receipt"].startswith("REC-")


@pytest.mark.anyio
async def test_langchain_tool_conversion():
    """Verifies that MCP tools can be transformed into LangChain StructuredTools."""
    lc_tools = await mcp_client_manager.get_langchain_tools()
    assert len(lc_tools) >= 8

    tool_names = [t.name for t in lc_tools]
    assert "search_jobs" in tool_names
    assert "generate_tailored_resume" in tool_names
    assert "prepare_application_draft" in tool_names

    for tool in lc_tools:
        assert isinstance(tool, StructuredTool)
        assert tool.name
        assert tool.description
