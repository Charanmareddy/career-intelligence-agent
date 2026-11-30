"""
Career Intelligence Multi-Agent Shared State
============================================
Defines the schema and state transitions for the LangGraph multi-agent workflow.
"""

from typing import Annotated, Dict, Any, List, Optional
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages


class CareerAgentState(TypedDict):
    """
    Shared blackboard state across all autonomous agents in the career intelligence system.
    """
    messages: Annotated[List[Any], add_messages]
    user_id: Optional[str]
    resume_id: Optional[str]
    target_role: Optional[str]
    preferences: Dict[str, Any]
    discovered_jobs: List[Dict[str, Any]]
    top_matches: List[Dict[str, Any]]
    selected_job_id: Optional[str]
    tailored_resume_markdown: Optional[str]
    cover_letter_text: Optional[str]
    application_id: Optional[str]
    approval_token: Optional[str]
    is_approved: bool
    current_step: str
    workflow_status: str
    confirmation_receipt: Optional[str]
    errors: List[str]


def create_initial_state(
    resume_id: Optional[str] = None,
    target_role: Optional[str] = None,
    user_id: Optional[str] = None,
    preferences: Optional[Dict[str, Any]] = None,
    selected_job_id: Optional[str] = None,
    approval_token: Optional[str] = None,
    is_approved: bool = False,
) -> CareerAgentState:
    """Helper to instantiate an initialized CareerAgentState dict."""
    return {
        "messages": [],
        "user_id": user_id,
        "resume_id": resume_id,
        "target_role": target_role or "AI Engineer",
        "preferences": preferences or {"location": "Remote", "remote_only": False, "limit": 5},
        "discovered_jobs": [],
        "top_matches": [],
        "selected_job_id": selected_job_id,
        "tailored_resume_markdown": None,
        "cover_letter_text": None,
        "application_id": None,
        "approval_token": approval_token,
        "is_approved": is_approved,
        "current_step": "INITIALIZED",
        "workflow_status": "PENDING",
        "confirmation_receipt": None,
        "errors": [],
    }
