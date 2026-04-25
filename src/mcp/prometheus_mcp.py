"""Prometheus metrics via MCP server with direct HTTP API fallback."""
from __future__ import annotations

import json
from typing import Any, List, Optional

from src.collectors.prometheus_collector import PrometheusCollector
from src.core.interfaces import MetricsInterface
from src.mcp.client import MCPSession
from src.utils.logger import get_logger

log = get_logger(__name__)


class PrometheusMCPCollector(MetricsInterface):
    """MCP-first Prometheus collector with direct HTTP API fallback."""

    def __init__(
        self,
        direct: PrometheusCollector,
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

    async def instant_query(self, cluster: str, promql: str) -> List[Any]:
        if self._session:
            try:
                raw = await self._session.call_tool(
                    "instant_query", {"query": promql}
                )
                data = json.loads(raw) if isinstance(raw, str) else raw
                return data.get("result", []) if isinstance(data, dict) else []
            except Exception as exc:
                log.debug("prom_mcp.fallback", error=str(exc))
        return await self._direct.instant_query(cluster, promql)

    # All metric helpers delegate to direct (they build PromQL and call instant_query).
    async def get_pod_cpu_utilization(self, cluster: str, namespace: str, pod: str) -> Optional[float]:
        return await self._direct.get_pod_cpu_utilization(cluster, namespace, pod)

    async def get_pod_memory_utilization(self, cluster: str, namespace: str, pod: str) -> Optional[float]:
        return await self._direct.get_pod_memory_utilization(cluster, namespace, pod)

    async def get_pod_cpu_used_millicores(self, cluster: str, namespace: str, pod: str) -> Optional[float]:
        return await self._direct.get_pod_cpu_used_millicores(cluster, namespace, pod)

    async def get_pod_memory_used_bytes(self, cluster: str, namespace: str, pod: str) -> Optional[float]:
        return await self._direct.get_pod_memory_used_bytes(cluster, namespace, pod)

    async def get_node_cpu_utilization(self, cluster: str, node: str) -> Optional[float]:
        return await self._direct.get_node_cpu_utilization(cluster, node)

    async def get_node_memory_utilization(self, cluster: str, node: str) -> Optional[float]:
        return await self._direct.get_node_memory_utilization(cluster, node)

    async def get_cluster_cpu_utilization(self, cluster: str) -> Optional[float]:
        return await self._direct.get_cluster_cpu_utilization(cluster)

    async def get_cluster_memory_utilization(self, cluster: str) -> Optional[float]:
        return await self._direct.get_cluster_memory_utilization(cluster)
