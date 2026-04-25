"""Kubernetes data collection via MCP server.

Wraps KubernetesCollector with an MCP-first strategy: tries the MCP session
first; falls back to the direct Kubernetes Python client if unavailable.
"""
from __future__ import annotations

import json
from typing import List, Optional

from src.collectors.kubernetes_collector import KubernetesCollector
from src.core.interfaces import KubernetesInterface
from src.core.models import NodeInfo, PodInfo
from src.mcp.client import MCPSession
from src.utils.logger import get_logger

log = get_logger(__name__)


class KubernetesMCPCollector(KubernetesInterface):
    """MCP-first Kubernetes collector with direct-API fallback."""

    def __init__(
        self,
        direct: KubernetesCollector,
        session: Optional[MCPSession] = None,
    ) -> None:
        self._direct = direct
        self._session = session

    async def connect(self) -> None:
        await self._direct.connect()

    async def disconnect(self) -> None:
        await self._direct.disconnect()

    async def health_check(self) -> bool:
        if self._session:
            try:
                await self._session.call_tool("list_namespaces", {"limit": 1})
                return True
            except Exception:
                pass
        return await self._direct.health_check()

    # ─── Namespaces ──────────────────────────────────────────────────────────

    async def list_namespaces(self, cluster: str) -> List[str]:
        if self._session:
            try:
                raw = await self._session.call_tool("list_namespaces", {})
                return json.loads(raw) if isinstance(raw, str) else raw
            except Exception as exc:
                log.debug("k8s_mcp.fallback", op="list_namespaces", error=str(exc))
        return await self._direct.list_namespaces(cluster)

    # ─── Pods ────────────────────────────────────────────────────────────────

    async def list_pods(
        self, cluster: str, namespace: Optional[str] = None
    ) -> List[PodInfo]:
        if self._session:
            try:
                args = {"namespace": namespace} if namespace else {}
                raw = await self._session.call_tool("list_pods", args)
                data = json.loads(raw) if isinstance(raw, str) else raw
                # MCP result is raw K8s JSON; fall through to direct for typed model
                log.debug("k8s_mcp.list_pods", cluster=cluster, count=len(data))
            except Exception as exc:
                log.debug("k8s_mcp.fallback", op="list_pods", error=str(exc))
        return await self._direct.list_pods(cluster, namespace)

    async def get_pod(
        self, cluster: str, namespace: str, pod: str
    ) -> Optional[PodInfo]:
        return await self._direct.get_pod(cluster, namespace, pod)

    async def get_replica_count(
        self, cluster: str, namespace: str, owner_kind: str, owner_name: str
    ) -> Optional[int]:
        return await self._direct.get_replica_count(cluster, namespace, owner_kind, owner_name)

    # ─── Nodes ───────────────────────────────────────────────────────────────

    async def list_nodes(self, cluster: str) -> List[NodeInfo]:
        return await self._direct.list_nodes(cluster)

    async def get_node(self, cluster: str, node: str) -> Optional[NodeInfo]:
        return await self._direct.get_node(cluster, node)
