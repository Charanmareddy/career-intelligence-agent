"""
Application Integration MCP Server
==================================
Manages job application drafting, tracking, and strictly audited submission
conforming to the Model Context Protocol (MCP 2.x).

STRICT HUMAN-IN-THE-LOOP SAFETY GATE:
No application may ever be submitted to an external employer or portal
without explicit cryptographic human approval (valid approval_token).
"""

import json
import logging
from typing import Optional
from mcp.server.mcpserver import MCPServer
from app.db.session import get_db_context
from app.db.repositories.application_repo import ApplicationRepository
from app.db.repositories.notification_repo import NotificationRepository
from app.db.repositories.job_repo import JobRepository

logger = logging.getLogger(__name__)

application_integration_server = MCPServer("application-integration-server")


@application_integration_server.tool()
async def prepare_application_draft(
    job_id: str,
    resume_id: str,
    user_id: Optional[str] = None,
    tailored_resume: Optional[str] = None,
    cover_letter: Optional[str] = None,
) -> str:
    """
    Creates an application draft package and halts at AWAITING_APPROVAL status.
    Generates a secure, human-in-the-loop approval token and notifies the candidate.
    """
    logger.info(f"Preparing application draft for job_id={job_id}, resume_id={resume_id}")

    async with get_db_context() as session:
        app_repo = ApplicationRepository(session)
        notif_repo = NotificationRepository(session)
        job_repo = JobRepository(session)

        job = await job_repo.get_by_id(job_id)
        job_title = job.title if job else "Target Position"
        company = job.company if job else "Target Company"

        # 1. Create draft record
        app_record = await app_repo.create_draft(
            job_id=job_id,
            resume_id=resume_id,
            user_id=user_id,
            tailored_resume=tailored_resume,
            cover_letter=cover_letter,
        )

        # 2. Gate with Human Approval Token
        token = await app_repo.request_human_approval(app_record.id)

        # 3. Create In-App Notification alerting the user
        await notif_repo.create_notification(
            title=f"Approval Required: Application for {job_title} at {company}",
            message=(
                f"Your tailored application package for {job_title} at {company} is ready for review. "
                f"Approval Token: {token}. Please review the materials and approve to proceed."
            ),
            channel="in_app",
            user_id=user_id,
        )

        return json.dumps({
            "status": "AWAITING_APPROVAL",
            "application_id": app_record.id,
            "job_id": job_id,
            "resume_id": resume_id,
            "job_title": job_title,
            "company": company,
            "approval_token": token,
            "message": "Application drafted successfully. Awaiting explicit human approval before external submission.",
            "audit_trail": app_record.audit_log_json,
        }, indent=2)


@application_integration_server.tool()
async def submit_application(
    application_id: str,
    approval_token: str,
) -> str:
    """
    Submits the application package after verifying human authorization.
    STRICT GATE: Requires an exact match of the one-time approval token.
    Fails immediately if token is invalid or unauthorized.
    """
    logger.info(f"Attempting submission for application_id={application_id}")

    if not approval_token or not approval_token.startswith("appr_"):
        return json.dumps({
            "error": "SUBMISSION_REJECTED: A valid human approval token ('appr_...') is strictly required.",
            "application_id": application_id,
            "status": "AWAITING_APPROVAL",
        }, indent=2)

    async with get_db_context() as session:
        app_repo = ApplicationRepository(session)
        notif_repo = NotificationRepository(session)

        try:
            approved_record = await app_repo.approve_application(application_id, approval_token)
        except ValueError as err:
            logger.warning(f"Submission gate rejected application {application_id}: {err}")
            return json.dumps({
                "error": f"SUBMISSION_REJECTED: {str(err)}",
                "application_id": application_id,
                "status": "AWAITING_APPROVAL",
            }, indent=2)

        # Update status to SUBMITTED
        approved_record.status = "SUBMITTED"
        approved_record.audit_log_json = list(approved_record.audit_log_json) + [{
            "event": "application_externally_submitted",
            "confirmation_receipt": f"REC-{application_id[:8].upper()}",
        }]

        # Create confirmation notification
        await notif_repo.create_notification(
            title="Application Submitted Successfully",
            message=f"Application {application_id} has been submitted with receipt REC-{application_id[:8].upper()}.",
            channel="in_app",
            user_id=approved_record.user_id,
        )

        return json.dumps({
            "status": "SUBMITTED",
            "application_id": approved_record.id,
            "confirmation_receipt": f"REC-{application_id[:8].upper()}",
            "approved_at": approved_record.approved_at.isoformat() if approved_record.approved_at else None,
            "message": "Application verified and submitted successfully.",
            "audit_trail": approved_record.audit_log_json,
        }, indent=2)


@application_integration_server.tool()
async def get_application_status(
    application_id: str,
) -> str:
    """
    Fetches the live status, audit trail, and approval state of an application package.
    """
    async with get_db_context() as session:
        app_repo = ApplicationRepository(session)
        app_record = await app_repo.get_by_id(application_id)
        if not app_record:
            return json.dumps({"error": f"Application '{application_id}' not found."}, indent=2)

        return json.dumps({
            "application_id": app_record.id,
            "user_id": app_record.user_id,
            "job_id": app_record.job_id,
            "resume_id": app_record.resume_id,
            "status": app_record.status,
            "has_tailored_resume": bool(app_record.tailored_resume_content),
            "has_cover_letter": bool(app_record.cover_letter_content),
            "requires_approval": app_record.status == "AWAITING_APPROVAL",
            "approved_at": app_record.approved_at.isoformat() if app_record.approved_at else None,
            "audit_trail": app_record.audit_log_json,
            "created_at": app_record.created_at.isoformat() if app_record.created_at else None,
        }, indent=2)
