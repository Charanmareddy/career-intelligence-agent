"""
Career Intelligence Orchestrator Agent
======================================
Coordinates multi-agent goals, routes between discovery, preparation,
and enforces human-in-the-loop review boundaries.
"""

import logging
from typing import Dict, Any, Literal
from app.agents.state import CareerAgentState

logger = logging.getLogger(__name__)


async def orchestrator_node(state: CareerAgentState) -> Dict[str, Any]:
    """
    Main orchestrator node that evaluates overall pipeline progress
    and updates high-level status.
    """
    step = state.get("current_step", "INITIALIZED")
    status = state.get("workflow_status", "PENDING")
    logger.info(f"Orchestrator evaluating state: step='{step}', status='{status}'")

    return {
        "current_step": step,
        "workflow_status": status,
    }


def route_orchestrator(state: CareerAgentState) -> Literal["job_discovery", "application_prep", "submission_gate", "__end__"]:
    """
    Conditional routing function directing the workflow to the appropriate sub-agent node.
    """
    errors = state.get("errors", [])
    if errors and state.get("current_step") in ["JOB_DISCOVERY_ERROR", "PREPARATION_ERROR", "SUBMISSION_ERROR"]:
        logger.warning(f"Workflow encountered fatal errors: {errors}. Routing to END.")
        return "__end__"

    # Step 1: If no jobs have been discovered and no job is selected, run Job Discovery
    if not state.get("discovered_jobs") and not state.get("selected_job_id"):
        logger.info("Routing to 'job_discovery'")
        return "job_discovery"

    # Step 2: If jobs are found or selected, but application is not yet drafted, run Application Preparation
    if not state.get("application_id"):
        logger.info("Routing to 'application_prep'")
        return "application_prep"

    # Step 3: Application is drafted. Check human approval gate.
    if state.get("application_id") and not state.get("confirmation_receipt"):
        if state.get("is_approved"):
            logger.info("Application approved by human! Routing to 'submission_gate'")
            return "submission_gate"
        else:
            logger.info("Application awaiting human approval. Pausing workflow at gate.")
            return "__end__"

    # Step 4: Finished
    logger.info("Workflow completed. Routing to END.")
    return "__end__"
