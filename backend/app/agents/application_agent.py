"""
Application Preparation & Human Gate Agent
==========================================
Generates strictly grounded tailored resumes, authentic cover letters,
drafts application packages, and manages the human-in-the-loop submission gate.
"""

import logging
from typing import Dict, Any
from app.agents.state import CareerAgentState
from app.mcp.client_manager import mcp_client_manager

logger = logging.getLogger(__name__)


async def application_prep_node(state: CareerAgentState) -> Dict[str, Any]:
    """
    Drafts tailored application materials using Document Generation MCP Server,
    exports formatted Word documents, and creates an application draft in AWAITING_APPROVAL status.
    """
    resume_id = state.get("resume_id")
    job_id = state.get("selected_job_id")

    if not resume_id or not job_id:
        error_msg = f"Cannot prepare application: resume_id='{resume_id}', selected_job_id='{job_id}'"
        logger.error(error_msg)
        return {
            "errors": state.get("errors", []) + [error_msg],
            "current_step": "PREPARATION_ERROR",
        }

    logger.info(f"Preparing application materials for resume_id={resume_id}, job_id={job_id}")

    try:
        # 1. Generate Grounded Tailored Resume
        resume_res = await mcp_client_manager.call_tool(
            "document_generation",
            "generate_tailored_resume",
            {"resume_id": resume_id, "job_id": job_id}
        )
        tailored_md = resume_res.get("tailored_resume_markdown", "")

        # 2. Generate Authentic Cover Letter
        cover_res = await mcp_client_manager.call_tool(
            "document_generation",
            "generate_cover_letter",
            {"resume_id": resume_id, "job_id": job_id}
        )
        cover_letter = cover_res.get("cover_letter_text", "")

        # 3. Export Word Document (.docx)
        doc_filename = f"tailored_resume_{resume_id[:8]}_{job_id[:8]}.docx"
        await mcp_client_manager.call_tool(
            "document_generation",
            "export_docx",
            {"content_markdown": tailored_md, "output_filename": doc_filename}
        )

        # 4. Prepare Application Draft with Human Gate Token
        draft_res = await mcp_client_manager.call_tool(
            "application_integration",
            "prepare_application_draft",
            {
                "job_id": job_id,
                "resume_id": resume_id,
                "user_id": state.get("user_id"),
                "tailored_resume": tailored_md,
                "cover_letter": cover_letter,
            }
        )

        app_id = draft_res.get("application_id")
        approval_token = draft_res.get("approval_token")

        return {
            "tailored_resume_markdown": tailored_md,
            "cover_letter_text": cover_letter,
            "application_id": app_id,
            "approval_token": approval_token,
            "current_step": "APPLICATION_DRAFTED",
            "workflow_status": "AWAITING_APPROVAL",
        }

    except Exception as e:
        logger.error(f"Application preparation failed: {e}")
        return {
            "errors": state.get("errors", []) + [f"Preparation error: {str(e)}"],
            "current_step": "PREPARATION_ERROR",
        }


async def submission_gate_node(state: CareerAgentState) -> Dict[str, Any]:
    """
    Human-in-the-Loop submission gate.
    If is_approved is True and valid approval_token is supplied, executes submission.
    Otherwise, pauses execution and maintains AWAITING_APPROVAL state.
    """
    app_id = state.get("application_id")
    token = state.get("approval_token")
    is_approved = state.get("is_approved", False)

    logger.info(f"Submission Gate evaluated: app_id={app_id}, is_approved={is_approved}")

    if not is_approved or not token:
        logger.info(f"Application {app_id} halted at human-in-the-loop gate.")
        return {
            "current_step": "AWAITING_HUMAN_APPROVAL",
            "workflow_status": "AWAITING_APPROVAL",
        }

    try:
        # Submit verified application
        submit_res = await mcp_client_manager.call_tool(
            "application_integration",
            "submit_application",
            {"application_id": app_id, "approval_token": token}
        )

        if "error" in submit_res:
            return {
                "errors": state.get("errors", []) + [submit_res["error"]],
                "current_step": "SUBMISSION_REJECTED",
                "workflow_status": "AWAITING_APPROVAL",
            }

        return {
            "confirmation_receipt": submit_res.get("confirmation_receipt"),
            "current_step": "SUBMITTED",
            "workflow_status": "COMPLETED",
        }

    except Exception as e:
        logger.error(f"Submission failed: {e}")
        return {
            "errors": state.get("errors", []) + [f"Submission error: {str(e)}"],
            "current_step": "SUBMISSION_ERROR",
        }
