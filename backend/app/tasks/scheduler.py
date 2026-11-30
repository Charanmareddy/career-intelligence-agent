"""
Background Task Scheduler & Autonomous Dispatcher
==================================================
Manages periodic job discovery scanning, background match evaluations,
and automated alert dispatching for registered candidate profiles.
"""

import asyncio
import logging
from typing import Optional, Dict, Any, List
from app.agents.state import create_initial_state
from app.agents.job_discovery_agent import job_discovery_node
from app.mcp.client_manager import mcp_client_manager
from app.db.session import get_db_context
from app.db.repositories.resume_repo import ResumeRepository

logger = logging.getLogger(__name__)


class CareerBackgroundScheduler:
    """
    Manages automated periodic tasks and async job discovery sweeps.
    """

    def __init__(self):
        self._running_tasks: Dict[str, asyncio.Task] = {}
        self._is_active = False

    async def execute_discovery_sweep(
        self,
        resume_id: str,
        target_role: str = "AI Engineer",
        location: str = "Remote",
        min_alert_score: float = 75.0,
        user_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Executes an autonomous discovery sweep for a candidate.
        If a new high-compatibility role (> min_alert_score) is detected,
        dispatches an immediate priority notification.
        """
        logger.info(f"Executing discovery sweep for resume {resume_id}, role: {target_role}")

        state = create_initial_state(
            resume_id=resume_id,
            target_role=target_role,
            user_id=user_id,
            preferences={"location": location, "limit": 5},
        )

        result = await job_discovery_node(state)
        matches = result.get("top_matches", [])

        high_matches = [m for m in matches if m.get("overall_match_score", 0.0) >= min_alert_score]

        if high_matches:
            top = high_matches[0]
            alert_msg = (
                f"Autonomous sweep detected {len(high_matches)} high-match roles for {target_role}! "
                f"Top opportunity: {top['title']} at {top['company']} ({top['overall_match_score']:.1f}% match)."
            )
            await mcp_client_manager.call_tool(
                "notification",
                "send_in_app_notification",
                {"title": "High-Compatibility Match Alert", "message": alert_msg, "user_id": user_id}
            )

        return {
            "status": "completed",
            "total_discovered": len(matches),
            "high_matches_count": len(high_matches),
            "top_match": high_matches[0] if high_matches else (matches[0] if matches else None),
        }


scheduler = CareerBackgroundScheduler()
