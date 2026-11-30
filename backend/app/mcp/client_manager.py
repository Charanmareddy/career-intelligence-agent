"""
MCP Client Manager & Unified In-Process Tool Registry
=====================================================
Orchestrates connections to all in-process Model Context Protocol (MCP 2.x) servers,
enabling synchronous/asynchronous tool execution and native conversion into
LangChain StructuredTool instances for LangGraph multi-agent systems.
"""

import json
import logging
from typing import Dict, Any, List, Optional
from mcp.server.mcpserver import MCPServer
from langchain_core.tools import StructuredTool

from app.mcp.job_discovery_server import job_discovery_server
from app.mcp.document_generation_server import document_generation_server
from app.mcp.notification_server import notification_server
from app.mcp.application_integration_server import application_integration_server

logger = logging.getLogger(__name__)


class MCPClientManager:
    """
    Centralized controller for managing and invoking MCP servers within the Career Intelligence Agent.
    """

    def __init__(self):
        self._servers: Dict[str, MCPServer] = {
            "job_discovery": job_discovery_server,
            "document_generation": document_generation_server,
            "notification": notification_server,
            "application_integration": application_integration_server,
        }

    def get_server(self, server_name: str) -> Optional[MCPServer]:
        """Returns the MCPServer instance by name."""
        return self._servers.get(server_name)

    async def list_tools_for_server(self, server_name: str) -> List[Any]:
        """Returns the list of tools registered on a specific MCP server."""
        server = self._servers.get(server_name)
        if not server:
            raise ValueError(f"Unknown MCP server: '{server_name}'. Available: {list(self._servers.keys())}")
        return await server.list_tools()

    async def list_all_tools(self) -> Dict[str, List[str]]:
        """Returns a mapping of server names to registered tool names."""
        result = {}
        for name, server in self._servers.items():
            tools = await server.list_tools()
            result[name] = [t.name for t in tools]
        return result

    async def call_tool(
        self,
        server_name: str,
        tool_name: str,
        arguments: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """
        Executes a tool on the designated MCP server asynchronously and returns
        the parsed JSON or text result.
        """
        server = self._servers.get(server_name)
        if not server:
            raise ValueError(f"Unknown MCP server: '{server_name}'")

        args = arguments or {}
        logger.debug(f"Calling MCP tool '{tool_name}' on server '{server_name}' with args {args}")

        response = await server.call_tool(tool_name, args)

        if response.is_error:
            err_msg = response.content[0].text if response.content else "Unknown MCP tool execution error"
            raise RuntimeError(f"MCP tool '{tool_name}' on server '{server_name}' failed: {err_msg}")

        if response.content:
            first_content = response.content[0]
            raw_text = getattr(first_content, "text", "")
            try:
                return json.loads(raw_text)
            except (json.JSONDecodeError, TypeError):
                return raw_text

        return response.structured_content

    async def get_langchain_tools(self, server_name: Optional[str] = None) -> List[StructuredTool]:
        """
        Translates registered MCP tools into LangChain StructuredTools
        compatible with LangGraph agents and LLM tool calling.
        """
        target_servers = (
            {server_name: self._servers[server_name]}
            if server_name and server_name in self._servers
            else self._servers
        )

        lc_tools: List[StructuredTool] = []

        for s_name, server in target_servers.items():
            tools = await server.list_tools()
            for t in tools:
                tool_name = t.name
                tool_desc = t.description or f"MCP tool: {tool_name}"

                # Factory closure to capture s_name and tool_name correctly
                def make_runner(current_server: str, current_tool: str):
                    async def runner(**kwargs) -> Any:
                        return await self.call_tool(current_server, current_tool, kwargs)
                    return runner

                structured_tool = StructuredTool.from_function(
                    coroutine=make_runner(s_name, tool_name),
                    name=tool_name,
                    description=tool_desc,
                )
                lc_tools.append(structured_tool)

        return lc_tools


# Global singleton client manager instance
mcp_client_manager = MCPClientManager()
