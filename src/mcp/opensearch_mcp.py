"""OpenSearch log collection via MCP server with direct client fallback."""
from __future__ import annotations

import json
from typing import AsyncIterator, List, Optional

from src.collectors.opensearch_collector import OpenSearchCollector
from src.core.interfaces import LogsInterface
from src.core.models import LogEntry
from src.mcp.client import MCPSession
from src.utils.logger import get_logger

log = get_logger(__name__)


class OpenSearchMCPCollector(LogsInterface):
    """MCP-first OpenSearch collector with direct client fallback."""

    def __init__(
        self,
        direct: OpenSearchCollector,
        session: Optional[MCPSession] = None,
    ) -> None:
        self._direct = direct
        self._session = session

    async def connect(self) -> None:
        await self._direct.connect()

    async def disconnect(self) -> None:
        await self._direct.disconnect()

    async def health_check(self) -> bool:
        return await self._direct.health_check()

    async def get_pod_logs(
        self,
        cluster: str,
        namespace: str,
        pod: str,
        container: Optional[str] = None,
        lines: int = 100,
    ) -> List[LogEntry]:
        if self._session:
            try:
                query = {
                    "index": f"logs-{cluster}-{namespace}-*",
                    "body": {
                        "query": {
                            "bool": {
                                "must": [
                                    {"term": {"kubernetes.pod_name.keyword": pod}},
                                    {"term": {"kubernetes.namespace_name.keyword": namespace}},
                                ]
                            }
                        },
                        "sort": [{"@timestamp": {"order": "desc"}}],
                        "size": lines,
                    },
                }
                raw = await self._session.call_tool("search", query)
                data = json.loads(raw) if isinstance(raw, str) else raw
                hits = data.get("hits", {}).get("hits", [])
                entries = [
                    self._direct._to_log_entry(h["_source"], cluster) for h in hits
                ]
                return list(reversed(entries))
            except Exception as exc:
                log.debug("os_mcp.fallback", op="get_pod_logs", error=str(exc))

        return await self._direct.get_pod_logs(cluster, namespace, pod, container, lines)

    async def stream_pod_logs(
        self,
        cluster: str,
        namespace: str,
        pod: str,
        container: Optional[str] = None,
        tail_lines: int = 50,
    ) -> AsyncIterator[LogEntry]:
        # Streaming always uses the direct collector (poll-based)
        async for entry in self._direct.stream_pod_logs(
            cluster, namespace, pod, container, tail_lines=tail_lines
        ):
            yield entry
