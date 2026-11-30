"""
MCP Tool Servers and Integration Layer
======================================
Provides Model Context Protocol (MCP 2.x) servers for autonomous job discovery,
document generation, notification dispatch, and gated application workflows.
"""

from app.mcp.job_discovery_server import job_discovery_server
from app.mcp.document_generation_server import document_generation_server
from app.mcp.notification_server import notification_server
from app.mcp.application_integration_server import application_integration_server
from app.mcp.client_manager import mcp_client_manager, MCPClientManager

__all__ = [
    "job_discovery_server",
    "document_generation_server",
    "notification_server",
    "application_integration_server",
    "mcp_client_manager",
    "MCPClientManager",
]
