"""
Notification MCP Server
=======================
Provides multi-channel user alerts (In-App and Email) conforming to
the Model Context Protocol (MCP 2.x).
"""

import json
import logging
from typing import Optional
from mcp.server.mcpserver import MCPServer
from app.db.session import get_db_context
from app.db.repositories.notification_repo import NotificationRepository

logger = logging.getLogger(__name__)

notification_server = MCPServer("notification-server")


@notification_server.tool()
async def send_in_app_notification(
    title: str,
    message: str,
    user_id: Optional[str] = None,
) -> str:
    """
    Creates and records a real-time in-app notification for the candidate.
    """
    logger.info(f"Dispatching in-app alert: '{title}'")
    async with get_db_context() as session:
        repo = NotificationRepository(session)
        notif = await repo.create_notification(
            title=title,
            message=message,
            channel="in_app",
            user_id=user_id,
        )
        return json.dumps({
            "status": "created",
            "notification_id": notif.id,
            "title": notif.title,
            "channel": notif.channel,
            "created_at": notif.created_at.isoformat() if notif.created_at else None,
        }, indent=2)


@notification_server.tool()
async def send_email_notification(
    recipient_email: str,
    subject: str,
    body: str,
    user_id: Optional[str] = None,
) -> str:
    """
    Sends an email notification to the candidate regarding matches or required approvals.
    Persists audit record and simulates secure SMTP delivery.
    """
    logger.info(f"Dispatching email to '{recipient_email}': '{subject}'")
    async with get_db_context() as session:
        repo = NotificationRepository(session)
        notif = await repo.create_notification(
            title=subject,
            message=f"To: {recipient_email}\n\n{body}",
            channel="email",
            user_id=user_id,
        )
        # Mark as sent upon simulated SMTP dispatch
        await repo.mark_as_sent(notif.id)

        return json.dumps({
            "status": "sent",
            "notification_id": notif.id,
            "recipient_email": recipient_email,
            "subject": subject,
            "channel": "email",
            "dispatched_at": notif.sent_at.isoformat() if notif.sent_at else None,
        }, indent=2)


@notification_server.tool()
async def list_pending_notifications(limit: int = 20) -> str:
    """
    Retrieves pending, undelivered alerts requiring attention.
    """
    async with get_db_context() as session:
        repo = NotificationRepository(session)
        pending = await repo.list_pending(limit=limit)
        items = [{
            "id": n.id,
            "title": n.title,
            "channel": n.channel,
            "message": n.message[:150] + "..." if len(n.message) > 150 else n.message,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        } for n in pending]
        return json.dumps({"count": len(items), "notifications": items}, indent=2)
