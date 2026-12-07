"""
Agentic Career Intelligence API Endpoints (Phase 2)
===================================================
Provides REST API access to LangGraph multi-agent workflows,
MCP tool executions, background sweeps, candidate preferences,
and human-in-the-loop application gates.
"""

from pathlib import Path
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.db.session import get_db_context
from app.db.repositories.application_repo import ApplicationRepository
from app.db.repositories.notification_repo import NotificationRepository
from app.db.repositories.job_repo import JobRepository
from app.db.repositories.resume_repo import ResumeRepository
from app.models.user import User
from app.agents.state import create_initial_state
from app.agents.job_discovery_agent import job_discovery_node
from app.agents.application_agent import application_prep_node, submission_gate_node
from app.mcp.client_manager import mcp_client_manager
from app.tasks.scheduler import scheduler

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


class ApplicationRejectRequest(BaseModel):
    reason: str = Field(default="Declined by candidate during review.", description="Reason for rejecting draft")


class DiscoverySweepRequest(BaseModel):
    resume_id: Optional[str] = Field(default=None, description="Candidate resume ID")
    target_role: str = Field(default="AI Engineer", description="Target role to monitor")
    location: str = Field(default="Remote", description="Preferred job location")
    min_alert_score: float = Field(default=70.0, ge=0.0, le=100.0, description="Minimum compatibility threshold for alerts")
    user_id: Optional[str] = Field(default=None, description="Optional user ID")


class CareerProfileUpdateRequest(BaseModel):
    full_name: str = Field(default="Candidate", description="Candidate display name")
    email: str = Field(default="candidate@careeragent.local", description="Notification email")
    target_roles: List[str] = Field(default_factory=lambda: ["AI Engineer"], description="Preferred roles")
    preferred_locations: List[str] = Field(default_factory=lambda: ["Remote"], description="Preferred locations")
    remote_only: bool = Field(default=True, description="Filter remote jobs only")
    min_alert_score: float = Field(default=75.0, ge=0.0, le=100.0, description="Alert threshold percentage")
    notification_channel: str = Field(default="in_app", description="in_app, email, or both")


# ─────────────────────────────────────────────────────────────────────────────
# Discovery & Application Preparation Endpoints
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
    """Lists drafted, approved, rejected, and submitted application packages."""
    async with get_db_context() as session:
        repo = ApplicationRepository(session)
        job_repo = JobRepository(session)
        if status_filter and status_filter.upper() != "ALL":
            records = await repo.list_by_status(status_filter.upper())
        else:
            records = await repo.list_all(limit=50)

        items = []
        for r in records:
            job = await job_repo.get_by_id(r.job_id)
            items.append({
                "id": r.id,
                "job_id": r.job_id,
                "resume_id": r.resume_id,
                "job_title": job.title if job else "Position",
                "company": job.company if job else "Company",
                "location": job.location if job else "Remote",
                "status": r.status,
                "approval_token": r.approval_token,
                "tailored_resume_preview": r.tailored_resume_content[:200] + "..." if r.tailored_resume_content else None,
                "cover_letter_preview": r.cover_letter_content[:200] + "..." if r.cover_letter_content else None,
                "approved_at": r.approved_at.isoformat() if r.approved_at else None,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            })
        return {"count": len(items), "applications": items}


@router.get("/applications/{application_id}")
async def get_application_details(application_id: str):
    """Retrieves full tailored resume, cover letter, audit trail, and status for one application."""
    async with get_db_context() as session:
        repo = ApplicationRepository(session)
        job_repo = JobRepository(session)
        record = await repo.get_by_id(application_id)
        if not record:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Application '{application_id}' not found.")
        job = await job_repo.get_by_id(record.job_id)
        return {
            "id": record.id,
            "job_id": record.job_id,
            "resume_id": record.resume_id,
            "job_title": job.title if job else "Position",
            "company": job.company if job else "Company",
            "location": job.location if job else "Remote",
            "status": record.status,
            "approval_token": record.approval_token,
            "tailored_resume_markdown": record.tailored_resume_content or "",
            "cover_letter_text": record.cover_letter_content or "",
            "audit_trail": record.audit_log_json,
            "approved_at": record.approved_at.isoformat() if record.approved_at else None,
            "created_at": record.created_at.isoformat() if record.created_at else None,
        }


@router.post("/applications/{application_id}/reject")
async def reject_application(application_id: str, request: ApplicationRejectRequest):
    """Declines an application draft during human-in-the-loop review."""
    async with get_db_context() as session:
        repo = ApplicationRepository(session)
        notif_repo = NotificationRepository(session)
        try:
            record = await repo.reject_application(application_id, reason=request.reason)
        except ValueError as err:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err))

        await notif_repo.create_notification(
            title="Application Draft Declined",
            message=f"Application {application_id} was rejected during review. Reason: {request.reason}",
            channel="in_app",
            user_id=record.user_id,
        )
        return {
            "status": record.status,
            "application_id": record.id,
            "audit_trail": record.audit_log_json,
        }


@router.post("/applications/{application_id}/export-docx")
async def export_application_docx(application_id: str):
    """Exports the tailored resume for an application into a styled Microsoft Word (.docx) file."""
    async with get_db_context() as session:
        repo = ApplicationRepository(session)
        record = await repo.get_by_id(application_id)
        if not record:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Application '{application_id}' not found.")
        if not record.tailored_resume_content:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Application has no tailored resume content to export.")

        filename = f"application_{record.id[:8]}_tailored_resume.docx"
        content_md = record.tailored_resume_content

    export_res = await mcp_client_manager.call_tool(
        "document_generation",
        "export_docx",
        {"content_markdown": content_md, "output_filename": filename}
    )
    return export_res


@router.get("/applications/{application_id}/download-docx")
async def download_application_docx(application_id: str):
    """Downloads the exported .docx resume file for the given application."""
    export_res = await export_application_docx(application_id)
    file_path = Path(export_res["file_path"])
    if not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exported DOCX file could not be located.")
    return FileResponse(
        path=str(file_path),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=export_res["filename"],
    )


# ─────────────────────────────────────────────────────────────────────────────
# Notifications & Autonomous Discovery Sweeps
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/notifications")
async def list_notifications(limit: int = 30):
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
            "sent_at": n.sent_at.isoformat() if n.sent_at else None,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        } for n in notifs]
        return {"count": len(items), "notifications": items}


@router.post("/notifications/{notification_id}/mark-sent")
async def mark_notification_sent(notification_id: str):
    """Marks a notification as acknowledged / delivered."""
    async with get_db_context() as session:
        repo = NotificationRepository(session)
        try:
            record = await repo.mark_as_sent(notification_id)
        except ValueError as err:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err))
        return {
            "id": record.id,
            "status": record.status,
            "sent_at": record.sent_at.isoformat() if record.sent_at else None,
        }


@router.post("/discovery-sweep")
async def trigger_discovery_sweep(request: DiscoverySweepRequest):
    """Triggers an autonomous background discovery sweep and emits match alerts."""
    summary = await scheduler.execute_discovery_sweep(
        resume_id=request.resume_id,
        target_role=request.target_role,
        location=request.location,
        min_alert_score=request.min_alert_score,
        user_id=request.user_id,
    )
    return summary


@router.get("/discovery-sweep/history")
async def get_discovery_sweep_history():
    """Returns recent autonomous sweep logs and scheduler worker status."""
    return {
        "worker_status": scheduler.get_worker_status(),
        "history": scheduler.get_sweep_history(),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Career Profile & Dashboard Summary
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/profile")
async def get_career_profile():
    """Loads the primary candidate profile & job preferences from the database."""
    async with get_db_context() as session:
        stmt = select(User).limit(1)
        user = (await session.execute(stmt)).scalars().first()
        if not user:
            user = User(
                email="candidate@careeragent.local",
                full_name="Candidate",
                preferences_json={
                    "target_roles": ["AI Engineer", "Full Stack AI Applications Developer"],
                    "preferred_locations": ["Remote"],
                    "remote_only": True,
                    "min_alert_score": 75.0,
                    "notification_channel": "in_app",
                }
            )
            session.add(user)
            await session.flush()

        return {
            "id": user.id,
            "full_name": user.full_name,
            "email": user.email,
            "preferences": user.preferences_json,
        }


@router.put("/profile")
async def update_career_profile(request: CareerProfileUpdateRequest):
    """Persists candidate profile and autonomous discovery preferences."""
    async with get_db_context() as session:
        stmt = select(User).limit(1)
        user = (await session.execute(stmt)).scalars().first()
        prefs = {
            "target_roles": request.target_roles,
            "preferred_locations": request.preferred_locations,
            "remote_only": request.remote_only,
            "min_alert_score": request.min_alert_score,
            "notification_channel": request.notification_channel,
        }
        if not user:
            user = User(
                email=request.email,
                full_name=request.full_name,
                preferences_json=prefs,
            )
            session.add(user)
        else:
            user.full_name = request.full_name
            user.email = request.email
            user.preferences_json = prefs
        await session.flush()
        return {
            "status": "updated",
            "id": user.id,
            "full_name": user.full_name,
            "email": user.email,
            "preferences": user.preferences_json,
        }


@router.get("/dashboard-summary")
async def get_dashboard_summary():
    """Returns real-time Phase 1 + Phase 2 platform metrics and MCP server status."""
    async with get_db_context() as session:
        resumes = await ResumeRepository(session).list_resumes(limit=100)
        jobs = await JobRepository(session).list_active_jobs(limit=100)
        apps = await ApplicationRepository(session).list_all(limit=100)
        notifs = await NotificationRepository(session).list_user_notifications(user_id=None, limit=100)

    mcp_tools = await mcp_client_manager.list_all_tools()
    awaiting = sum(1 for a in apps if a.status == "AWAITING_APPROVAL")
    submitted = sum(1 for a in apps if a.status == "SUBMITTED")
    pending_notifs = sum(1 for n in notifs if n.status == "PENDING")

    return {
        "resumes_count": len(resumes),
        "active_jobs_count": len(jobs),
        "applications_total": len(apps),
        "applications_awaiting_approval": awaiting,
        "applications_submitted": submitted,
        "notifications_total": len(notifs),
        "notifications_pending": pending_notifs,
        "mcp_servers": mcp_tools,
        "worker_status": scheduler.get_worker_status(),
    }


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
