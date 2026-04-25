"""MCP client factory and session manager.

Creates and maintains MCP client sessions for Kubernetes, Prometheus, and
OpenSearch MCP servers. Falls back to direct-API collectors when a server is
unavailable or disabled.
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Dict, List, Optional

from mcp import ClientSession, StdioServerParameters
from mcp.client.sse import sse_client
from mcp.client.stdio import stdio_client

from src.core.exceptions import MCPConnectionError
from src.utils.config_loader import MCPServerConfig
from src.utils.logger import get_logger

log = get_logger(__name__)


class MCPSession:
    """Wrapper around a connected MCP ClientSession."""

    def __init__(self, server_name: str, session: ClientSession) -> None:
        self.server_name = server_name
        self._session = session

    async def call_tool(self, tool: str, arguments: Dict[str, Any]) -> Any:
        """Call an MCP tool and return the parsed content."""
        try:
            result = await self._session.call_tool(tool, arguments)
            if result.content:
                return result.content[0].text if hasattr(result.content[0], "text") else result.content
            return None
        except Exception as exc:
            log.error("mcp.tool_error", server=self.server_name, tool=tool, error=str(exc))
            raise

    async def list_tools(self) -> List[str]:
        result = await self._session.list_tools()
        return [t.name for t in result.tools]


class MCPClientManager:
    """Manages the lifecycle of all MCP server connections."""

    def __init__(self) -> None:
        self._sessions: Dict[str, Optional[MCPSession]] = {
            "kubernetes": None,
            "prometheus": None,
            "opensearch": None,
        }
        self._tasks: List[asyncio.Task] = []

    async def connect_server(
        self, name: str, cfg: MCPServerConfig
    ) -> Optional[MCPSession]:
        """Connect to one MCP server; returns None if disabled or connection fails."""
        if not cfg.enabled:
            log.info("mcp.disabled", server=name)
            return None

        try:
            if cfg.transport == "stdio":
                session = await self._connect_stdio(name, cfg)
            elif cfg.transport == "sse":
                session = await self._connect_sse(name, cfg)
            else:
                log.warning("mcp.unknown_transport", server=name, transport=cfg.transport)
                return None

            self._sessions[name] = session
            tools = await session.list_tools()
            log.info("mcp.connected", server=name, tools=tools)
            return session

        except Exception as exc:
            log.warning(
                "mcp.connect_failed",
                server=name,
                error=str(exc),
                fallback="direct API will be used",
            )
            if not cfg.fallback_to_direct_api:
                raise MCPConnectionError(name, str(exc)) from exc
            return None

    async def _connect_stdio(self, name: str, cfg: MCPServerConfig) -> MCPSession:
        params = StdioServerParameters(
            command=cfg.command,
            args=cfg.args,
            env=cfg.env or None,
        )
        read, write = await stdio_client(params).__aenter__()
        session = ClientSession(read, write)
        await session.__aenter__()
        await session.initialize()
        return MCPSession(name, session)

    async def _connect_sse(self, name: str, cfg: MCPServerConfig) -> MCPSession:
        if not cfg.url:
            raise MCPConnectionError(name, "SSE transport requires a URL")
        read, write = await sse_client(cfg.url).__aenter__()
        session = ClientSession(read, write)
        await session.__aenter__()
        await session.initialize()
        return MCPSession(name, session)

    def get(self, name: str) -> Optional[MCPSession]:
        return self._sessions.get(name)

    @property
    def kubernetes(self) -> Optional[MCPSession]:
        return self._sessions.get("kubernetes")

    @property
    def prometheus(self) -> Optional[MCPSession]:
        return self._sessions.get("prometheus")

    @property
    def opensearch(self) -> Optional[MCPSession]:
        return self._sessions.get("opensearch")
