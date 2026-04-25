"""Mock ClusterService and MockServiceRegistry.

Used when mock_mode: true in config.yaml.  Returns pre-built static data from
mock_data.py so the API can be exercised without any real infrastructure.

The log stream yields a new fake log line every second, cycling through the
LOG_MESSAGES pool so the dashboard's live view is visually active.
"""
from __future__ import annotations

import asyncio
import itertools
from datetime import datetime, timezone
from typing import AsyncIterator, Dict, List, Optional

from src.core.exceptions import ClusterNotFoundError, NodeNotFoundError, PodNotFoundError
from src.core.models import (
    ClusterInfo,
    ClusterSummary,
    LogEntry,
    NodeInfo,
    PodInfo,
    PodPhase,
    ResourceRequirements,
    ResourceUtilization,
    TenantInfo,
    TenantStorageInfo,
)
from src.services import mock_data as md
from src.utils.logger import get_logger

log = get_logger(__name__)

_CLUSTER_META = {
    "ainext-cluster1": {
        "display_name": "AiNext Cluster 1 (us-east-1)",
        "api_server": "https://ainext-cluster1.example.com:6443",
        "labels": {"environment": "production", "region": "us-east-1"},
        "cpu_util": 52.4,
        "mem_util": 63.8,
    },
    "ainext-cluster2": {
        "display_name": "AiNext Cluster 2 (us-west-2)",
        "api_server": "https://ainext-cluster2.example.com:6443",
        "labels": {"environment": "production", "region": "us-west-2"},
        "cpu_util": 38.2,
        "mem_util": 47.1,
    },
}


class MockClusterService:
    """Returns static mock data for every method ClusterService exposes."""

    def __init__(self, cluster_name: str) -> None:
        self.name = cluster_name
        self._pods_by_ns: Dict[str, List[PodInfo]] = (
            md.CLUSTER_PODS.get(cluster_name, {})
        )
        self._nodes: List[NodeInfo] = md.CLUSTER_NODES.get(cluster_name, [])
        self._storage: Dict[str, TenantStorageInfo] = md.CLUSTER_STORAGE.get(cluster_name, {})
        self._meta = _CLUSTER_META.get(cluster_name, {})

    # ── Cluster ──────────────────────────────────────────────────────────────

    async def get_cluster_info(self) -> ClusterInfo:
        tenants = [await self.get_tenant(ns) for ns in self._pods_by_ns]
        nodes = await self.list_nodes()
        total_pods = sum(t.pod_count for t in tenants)
        total_running = sum(t.running_pod_count for t in tenants)
        return ClusterInfo(
            name=self.name,
            display_name=self._meta.get("display_name", self.name),
            api_server=self._meta.get("api_server", ""),
            labels=self._meta.get("labels", {}),
            tenants=tenants,
            nodes=nodes,
            summary=ClusterSummary(
                tenant_count=len(tenants),
                node_count=len(nodes),
                total_pod_count=total_pods,
                total_running_pod_count=total_running,
                cluster_cpu_utilization_percent=self._meta.get("cpu_util"),
                cluster_memory_utilization_percent=self._meta.get("mem_util"),
            ),
        )

    # ── Tenants ──────────────────────────────────────────────────────────────

    async def list_tenant_names(self) -> List[str]:
        return list(self._pods_by_ns.keys())

    async def get_tenant(self, namespace: str) -> TenantInfo:
        pods = self._pods_by_ns.get(namespace)
        if pods is None:
            from src.core.exceptions import TenantNotFoundError
            raise TenantNotFoundError(self.name, namespace)

        running = [p for p in pods if p.phase == PodPhase.RUNNING]
        cpu_req = sum(p.resources.cpu_request_millicores or 0 for p in pods)
        cpu_lim = sum(p.resources.cpu_limit_millicores or 0 for p in pods)
        mem_req = sum(p.resources.memory_request_bytes or 0 for p in pods)
        mem_lim = sum(p.resources.memory_limit_bytes or 0 for p in pods)
        cpu_utils = [p.utilization.cpu_utilization_percent for p in running if p.utilization]
        mem_utils = [p.utilization.memory_utilization_percent for p in running if p.utilization]
        cpu_used  = sum(p.utilization.cpu_used_millicores or 0 for p in running if p.utilization)
        mem_used  = sum(p.utilization.memory_used_bytes or 0 for p in running if p.utilization)

        return TenantInfo(
            name=namespace,
            namespace=namespace,
            cluster=self.name,
            pods=pods,
            pod_count=len(pods),
            running_pod_count=len(running),
            total_resources=ResourceRequirements(
                cpu_request_millicores=cpu_req or None,
                cpu_limit_millicores=cpu_lim or None,
                memory_request_bytes=mem_req or None,
                memory_limit_bytes=mem_lim or None,
            ),
            avg_utilization=ResourceUtilization(
                cpu_utilization_percent=round(sum(cpu_utils) / len(cpu_utils), 2) if cpu_utils else None,
                memory_utilization_percent=round(sum(mem_utils) / len(mem_utils), 2) if mem_utils else None,
            ),
            total_utilization=ResourceUtilization(
                cpu_used_millicores=cpu_used or None,
                memory_used_bytes=mem_used or None,
            ),
            storage=self._storage.get(namespace),
        )

    # ── Pods ─────────────────────────────────────────────────────────────────

    async def list_pods(self, namespace: Optional[str] = None) -> List[PodInfo]:
        if namespace:
            return list(self._pods_by_ns.get(namespace, []))
        return [p for pods in self._pods_by_ns.values() for p in pods]

    async def get_pod(self, namespace: str, pod: str) -> PodInfo:
        for p in self._pods_by_ns.get(namespace, []):
            if p.name == pod:
                return p
        raise PodNotFoundError(self.name, namespace, pod)

    # ── Nodes ────────────────────────────────────────────────────────────────

    async def list_nodes(self) -> List[NodeInfo]:
        # attach pods to each node
        all_pods = await self.list_pods()
        for node in self._nodes:
            node.pods = [p for p in all_pods if p.node_name == node.name]
            node.pod_count = len(node.pods)
        return list(self._nodes)

    async def get_node(self, node: str) -> NodeInfo:
        nodes = await self.list_nodes()
        for n in nodes:
            if n.name == node:
                return n
        raise NodeNotFoundError(self.name, node)

    # ── Logs ─────────────────────────────────────────────────────────────────

    async def get_pod_logs(
        self,
        namespace: str,
        pod: str,
        container: Optional[str] = None,
        lines: int = 100,
    ) -> List[LogEntry]:
        msgs = md.LOG_MESSAGES
        count = min(lines, 50)
        now = datetime.now(tz=timezone.utc)
        return [
            LogEntry(
                timestamp=now.replace(second=(i * 3) % 60),
                pod=pod,
                namespace=namespace,
                cluster=self.name,
                container=container or "app",
                message=msgs[i % len(msgs)][1],
                level=msgs[i % len(msgs)][0],
            )
            for i in range(count)
        ]

    async def stream_pod_logs(
        self,
        namespace: str,
        pod: str,
        container: Optional[str] = None,
        tail_lines: int = 50,
    ) -> AsyncIterator[LogEntry]:
        # Seed: send the last tail_lines mock lines immediately
        seed = await self.get_pod_logs(namespace, pod, container, tail_lines)
        for entry in seed:
            yield entry

        # Live: emit one new log line per second, cycling through the pool
        pool = itertools.cycle(enumerate(md.LOG_MESSAGES))
        while True:
            await asyncio.sleep(1)
            idx, (level, message) = next(pool)
            yield LogEntry(
                timestamp=datetime.now(tz=timezone.utc),
                pod=pod,
                namespace=namespace,
                cluster=self.name,
                container=container or "app",
                message=message,
                level=level,
            )

    # ── Storage ──────────────────────────────────────────────────────────────

    async def get_storage(
        self, namespace: Optional[str] = None
    ) -> List[TenantStorageInfo]:
        if namespace:
            s = self._storage.get(namespace)
            return [s] if s else []
        return list(self._storage.values())


# ─────────────────────────────────────────────────────────────────────────────

class MockServiceRegistry:
    """Drop-in replacement for ServiceRegistry when mock_mode is enabled."""

    def __init__(self) -> None:
        self._services: Dict[str, MockClusterService] = {
            name: MockClusterService(name)
            for name in md.CLUSTER_PODS
        }
        log.info("mock_registry.ready", clusters=list(self._services.keys()))

    def get(self, cluster_name: str) -> MockClusterService:
        svc = self._services.get(cluster_name)
        if not svc:
            raise ClusterNotFoundError(cluster_name)
        return svc

    def list_clusters(self) -> List[str]:
        return list(self._services.keys())

    def all(self) -> List[MockClusterService]:
        return list(self._services.values())
