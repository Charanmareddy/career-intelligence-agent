"""
Background Task Scheduler & Autonomous Dispatcher
==================================================
Manages periodic job discovery scanning, background match evaluations,
and automated alert dispatching for registered candidate profiles.
Supports both in-process asyncio background tasks and optional Celery+Redis workers.
"""

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
from app.agents.state import create_initial_state
from app.agents.job_discovery_agent import job_discovery_node
from app.mcp.client_manager import mcp_client_manager
from app.core.config import settings

logger = logging.getLogger(__name__)

# Optional Celery integration when Celery & Redis are installed and configured
celery_app = None
try:
    from celery import Celery  # type: ignore

    broker_url = settings.REDIS_URL or "redis://localhost:6379/0"
    celery_app = Celery("career_intelligence_worker", broker=broker_url, backend=broker_url)
    celery_app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
    )
except ImportError:
    celery_app = None


class CareerBackgroundScheduler:
    """
    Manages automated periodic tasks, sweep history, and async job discovery sweeps.
    """

    def __init__(self):
        self._running_tasks: Dict[str, asyncio.Task] = {}
        self._sweep_history: List[Dict[str, Any]] = []
        self._is_active = False

    async def execute_discovery_sweep(
        self,
        resume_id: Optional[str] = None,
        target_role: str = "AI Engineer",
        location: str = "Remote",
        min_alert_score: float = 70.0,
        user_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Executes an autonomous discovery sweep for a candidate.
        If new high-compatibility roles (>= min_alert_score) are detected,
        dispatches an immediate priority notification.
        """
        sweep_id = f"sweep_{uuid.uuid4().hex[:8]}"
        started_at = datetime.now(timezone.utc).isoformat()
        logger.info(f"[{sweep_id}] Executing discovery sweep for resume={resume_id}, role={target_role}")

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

        summary = {
            "sweep_id": sweep_id,
            "status": "completed",
            "target_role": target_role,
            "location": location,
            "min_alert_score": min_alert_score,
            "total_discovered": len(matches),
            "high_matches_count": len(high_matches),
            "top_match": high_matches[0] if high_matches else (matches[0] if matches else None),
            "executed_at": started_at,
        }
        self._sweep_history.insert(0, summary)
        self._sweep_history = self._sweep_history[:25]
        return summary

    def get_sweep_history(self) -> List[Dict[str, Any]]:
        """Returns recent autonomous discovery sweep summaries."""
        return list(self._sweep_history)

    def get_worker_status(self) -> Dict[str, Any]:
        """Reports background scheduler & optional Celery status."""
        return {
            "asyncio_scheduler": "ready",
            "celery_configured": celery_app is not None,
            "active_tasks": len(self._running_tasks),
            "recent_sweeps": len(self._sweep_history),
        }


scheduler = CareerBackgroundScheduler()


if celery_app is not None:
    @celery_app.task(name="career_agent.run_discovery_sweep")
    def run_discovery_sweep_task(
        resume_id: Optional[str] = None,
        target_role: str = "AI Engineer",
        location: str = "Remote",
        min_alert_score: float = 70.0,
    ) -> Dict[str, Any]:
        """Celery worker wrapper for autonomous job discovery sweeps."""
        return asyncio.run(
            scheduler.execute_discovery_sweep(
                resume_id=resume_id,
                target_role=target_role,
                location=location,
                min_alert_score=min_alert_score,
            )
        )
