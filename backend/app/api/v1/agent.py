"""
Agentic Career Intelligence API Endpoints (Phase 2)
===================================================
Provides REST API access to LangGraph multi-agent workflows,
MCP tool executions, and human-in-the-loop application gates.
"""

from typing import Optional, List, Dict, Any
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.db.session import get_db_context
from app.db.repositories.application_repo import ApplicationRepository
from app.db.repositories.notification_repo import NotificationRepository
from app.db.repositories.job_repo import JobRepository
from app.agents.state import create_initial_state
from app.agents.job_discovery_agent import job_discovery_node
from app.agents.application_agent import application_prep_node, submission_gate_node
from app.mcp.client_manager import mcp_client_manager

router = APIRouter(prefix="/agent", tags=["Agentic Career Intelligence"])


# ─────────────────────────────────────────────────────────────────────────────
# Request / Response Schemas
# ─────────────────────────────────────────────────────────────────────────────

class JobDiscoveryRequest(BaseModel):
    resume_id: Optional[str] = Field(default=None, description="Optional candidate resume ID for ATS scoring")
    target_role: str = Field(default="AI Engineer", description="Target job title or keywords")
    location: str = Field(default="Remote", description="Preferred location")
    remote_only: bool = Field(default=False, description="Filter remote positions only")
    limit: int = Field(default=5, ge=1, le=20, description="Max jobs to discover")


class ApplicationPrepRequest(BaseModel):
    resume_id: str = Field(description="Candidate resume ID")
    job_id: str = Field(description="Target job posting ID")
    user_id: Optional[str] = Field(default=None, description="Optional user ID")


class ApplicationApprovalRequest(BaseModel):
    application_id: str = Field(description="Drafted application record ID")
    approval_token: str = Field(description="One-time human authorization token ('appr_...')")


# ─────────────────────────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/discover-jobs")
async def discover_jobs(request: JobDiscoveryRequest):
    """
    Triggers the Job Discovery & Compatibility Agent:
    Searches active market roles and scores candidate compatibility using Phase 1 ATS weights.
    """
    state = create_initial_state(
        resume_id=request.resume_id,
        target_role=request.target_role,
        preferences={
            "location": request.location,
            "remote_only": request.remote_only,
            "limit": request.limit,
        }
    )
    result = await job_discovery_node(state)
    return {
        "status": "success",
        "target_role": request.target_role,
        "count": len(result.get("top_matches", [])),
        "matches": result.get("top_matches", []),
        "discovered_jobs": result.get("discovered_jobs", []),
        "selected_job_id": result.get("selected_job_id"),
    }


@router.post("/prepare-application")
async def prepare_application(request: ApplicationPrepRequest):
    """
    Triggers the Application Preparation Agent:
    Generates grounded tailored resume, authentic cover letter, exports .docx,
    and pauses at the AWAITING_APPROVAL human security gate.
    """
    state = create_initial_state(
        resume_id=request.resume_id,
        selected_job_id=request.job_id,
        user_id=request.user_id,
    )
    result = await application_prep_node(state)
    if "PREPARATION_ERROR" in result.get("current_step", ""):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.get("errors", ["Failed to prepare application"])[-1]
        )
    return {
        "status": "AWAITING_APPROVAL",
        "application_id": result.get("application_id"),
        "approval_token": result.get("approval_token"),
        "tailored_resume_markdown": result.get("tailored_resume_markdown"),
        "cover_letter_text": result.get("cover_letter_text"),
        "message": "Application drafted successfully. Human review and approval required before submission."
    }


@router.post("/approve-application")
async def approve_and_submit_application(request: ApplicationApprovalRequest):
    """
    Human-in-the-Loop Approval Action:
    Verifies human authorization token and submits the application.
    """
    state = {
        "application_id": request.application_id,
        "approval_token": request.approval_token,
        "is_approved": True,
        "errors": [],
    }
    result = await submission_gate_node(state)
    if "SUBMISSION_REJECTED" in result.get("current_step", ""):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=result.get("errors", ["Submission rejected: Invalid or unauthorized token"])[-1]
        )
    return {
        "status": "SUBMITTED",
        "application_id": request.application_id,
        "confirmation_receipt": result.get("confirmation_receipt"),
        "message": "Application verified and submitted successfully.",
    }


@router.get("/applications")
async def list_applications(status_filter: Optional[str] = None):
    """Lists drafted and submitted application packages."""
    async with get_db_context() as session:
        repo = ApplicationRepository(session)
        job_repo = JobRepository(session)
        if status_filter:
            records = await repo.list_by_status(status_filter)
        else:
            drafts = await repo.list_by_status("AWAITING_APPROVAL")
            submitted = await repo.list_by_status("SUBMITTED")
            approved = await repo.list_by_status("APPROVED")
            records = drafts + approved + submitted

        items = []
        for r in records:
            job = await job_repo.get_by_id(r.job_id)
            items.append({
                "id": r.id,
                "job_id": r.job_id,
                "job_title": job.title if job else "Position",
                "company": job.company if job else "Company",
                "status": r.status,
                "approval_token": r.approval_token,
                "tailored_resume_preview": r.tailored_resume_content[:200] + "..." if r.tailored_resume_content else None,
                "cover_letter_preview": r.cover_letter_content[:200] + "..." if r.cover_letter_content else None,
                "approved_at": r.approved_at.isoformat() if r.approved_at else None,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            })
        return {"count": len(items), "applications": items}


@router.get("/notifications")
async def list_notifications(limit: int = 20):
    """Retrieves recent user alerts and system notifications."""
    async with get_db_context() as session:
        repo = NotificationRepository(session)
        notifs = await repo.list_user_notifications(user_id=None, limit=limit)
        items = [{
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "channel": n.channel,
            "status": n.status,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        } for n in notifs]
        return {"count": len(items), "notifications": items}


@router.get("/jobs")
async def list_jobs(limit: int = 20):
    """Lists active job postings in the database."""
    async with get_db_context() as session:
        repo = JobRepository(session)
        jobs = await repo.list_active_jobs(limit=limit)
        items = [{
            "id": j.id,
            "title": j.title,
            "company": j.company,
            "location": j.location,
            "is_remote": j.is_remote,
            "requirements": j.requirements_json,
            "description": j.description,
            "posting_url": j.posting_url,
        } for j in jobs]
        return {"count": len(items), "jobs": items}
