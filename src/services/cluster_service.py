"""ClusterService — the main orchestration layer.

One ClusterService instance exists per monitored cluster. It holds references
to the K8s, Prometheus, OpenSearch, and Storage collectors for that cluster
and exposes high-level async methods used by the API routes.
"""
from __future__ import annotations

import asyncio
from typing import AsyncIterator, Dict, List, Optional

from src.core.exceptions import NodeNotFoundError, PodNotFoundError, TenantNotFoundError
from src.core.interfaces import KubernetesInterface, LogsInterface, MetricsInterface, StorageInterface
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
from src.utils.config_loader import ClusterConfig
from src.utils.logger import get_logger

log = get_logger(__name__)


class ClusterService:

    def __init__(
        self,
        config: ClusterConfig,
        k8s: KubernetesInterface,
        metrics: MetricsInterface,
        logs: LogsInterface,
        storage: StorageInterface,
        excluded_namespaces: Optional[List[str]] = None,
    ) -> None:
        self.config = config
        self.name = config.name
        self._k8s = k8s
        self._metrics = metrics
        self._logs = logs
        self._storage = storage
        self._excluded = set(
            excluded_namespaces or [
                "kube-system", "kube-public", "kube-node-lease",
                "monitoring", "logging", "observability",
                "cert-manager", "ingress-nginx", "default",
            ]
        )

    # ─── Tenant discovery ────────────────────────────────────────────────────

    async def _resolve_tenant_namespaces(self) -> List[str]:
        if self.config.tenant_namespaces:
            return self.config.tenant_namespaces
        all_ns = await self._k8s.list_namespaces(self.name)
        return [ns for ns in all_ns if ns not in self._excluded]

    # ─── Cluster ─────────────────────────────────────────────────────────────

    async def get_cluster_info(self) -> ClusterInfo:
        namespaces = await self._resolve_tenant_namespaces()

        tenants, nodes = await asyncio.gather(
            asyncio.gather(*[self.get_tenant(ns) for ns in namespaces]),
            self.list_nodes(),
        )

        cpu_util, mem_util = await asyncio.gather(
            self._metrics.get_cluster_cpu_utilization(self.name),
            self._metrics.get_cluster_memory_utilization(self.name),
        )

        total_pods = sum(t.pod_count for t in tenants)
        total_running = sum(t.running_pod_count for t in tenants)

        return ClusterInfo(
            name=self.name,
            display_name=self.config.display_name,
            api_server=self.config.api_server,
            labels=self.config.labels,
            tenants=list(tenants),
            nodes=nodes,
            summary=ClusterSummary(
                tenant_count=len(tenants),
                node_count=len(nodes),
                total_pod_count=total_pods,
                total_running_pod_count=total_running,
                cluster_cpu_utilization_percent=cpu_util,
                cluster_memory_utilization_percent=mem_util,
            ),
        )

    # ─── Tenants ─────────────────────────────────────────────────────────────

    async def list_tenant_names(self) -> List[str]:
        return await self._resolve_tenant_namespaces()

    async def get_tenant(self, namespace: str) -> TenantInfo:
        pods = await self._k8s.list_pods(self.name, namespace)

        # Enrich pods with Prometheus utilization metrics concurrently
        await asyncio.gather(*[self._enrich_pod_metrics(p) for p in pods])

        # Aggregate
        total_cpu_req = total_cpu_lim = total_mem_req = total_mem_lim = 0.0
        total_cpu_used = total_mem_used = 0.0
        cpu_utils: List[float] = []
        mem_utils: List[float] = []

        for p in pods:
            r = p.resources
            total_cpu_req += r.cpu_request_millicores or 0
            total_cpu_lim += r.cpu_limit_millicores or 0
            total_mem_req += r.memory_request_bytes or 0
            total_mem_lim += r.memory_limit_bytes or 0
            if p.utilization:
                if p.utilization.cpu_utilization_percent is not None:
                    cpu_utils.append(p.utilization.cpu_utilization_percent)
                if p.utilization.memory_utilization_percent is not None:
                    mem_utils.append(p.utilization.memory_utilization_percent)
                total_cpu_used += p.utilization.cpu_used_millicores or 0
                total_mem_used += p.utilization.memory_used_bytes or 0

        running = sum(1 for p in pods if p.phase == PodPhase.RUNNING)

        storage: Optional[TenantStorageInfo] = None
        try:
            storage = await self._storage.get_tenant_storage(self.name, namespace)
        except Exception as exc:
            log.warning("tenant.storage_error", namespace=namespace, error=str(exc))

        return TenantInfo(
            name=namespace,
            namespace=namespace,
            cluster=self.name,
            pods=pods,
            pod_count=len(pods),
            running_pod_count=running,
            total_resources=ResourceRequirements(
                cpu_request_millicores=total_cpu_req or None,
                cpu_limit_millicores=total_cpu_lim or None,
                memory_request_bytes=total_mem_req or None,
                memory_limit_bytes=total_mem_lim or None,
            ),
            avg_utilization=ResourceUtilization(
                cpu_utilization_percent=round(sum(cpu_utils) / len(cpu_utils), 2) if cpu_utils else None,
                memory_utilization_percent=round(sum(mem_utils) / len(mem_utils), 2) if mem_utils else None,
            ),
            total_utilization=ResourceUtilization(
                cpu_used_millicores=total_cpu_used or None,
                memory_used_bytes=total_mem_used or None,
            ),
            storage=storage,
        )

    # ─── Pods ────────────────────────────────────────────────────────────────

    async def list_pods(self, namespace: Optional[str] = None) -> List[PodInfo]:
        pods = await self._k8s.list_pods(self.name, namespace)
        await asyncio.gather(*[self._enrich_pod_metrics(p) for p in pods])
        return pods

    async def get_pod(self, namespace: str, pod: str) -> PodInfo:
        p = await self._k8s.get_pod(self.name, namespace, pod)
        if not p:
            raise PodNotFoundError(self.name, namespace, pod)
        await self._enrich_pod_metrics(p)
        return p

    async def _enrich_pod_metrics(self, pod: PodInfo) -> None:
        if pod.phase != PodPhase.RUNNING:
            return
        ns, name = pod.namespace, pod.name
        cpu_util, mem_util, cpu_used, mem_used = await asyncio.gather(
            self._metrics.get_pod_cpu_utilization(self.name, ns, name),
            self._metrics.get_pod_memory_utilization(self.name, ns, name),
            self._metrics.get_pod_cpu_used_millicores(self.name, ns, name),
            self._metrics.get_pod_memory_used_bytes(self.name, ns, name),
        )
        pod.utilization = ResourceUtilization(
            cpu_utilization_percent=cpu_util,
            memory_utilization_percent=mem_util,
            cpu_used_millicores=cpu_used,
            memory_used_bytes=mem_used,
        )
        # Replica count from owner workload
        if pod.owner_kind and pod.owner_name:
            pod.replica_count = await self._k8s.get_replica_count(
                self.name, pod.namespace, pod.owner_kind, pod.owner_name
            )

    # ─── Nodes ───────────────────────────────────────────────────────────────

    async def list_nodes(self) -> List[NodeInfo]:
        nodes = await self._k8s.list_nodes(self.name)
        await asyncio.gather(*[self._enrich_node_metrics(n) for n in nodes])
        for node in nodes:
            node.pods = [
                p for p in await self._k8s.list_pods(self.name)
                if p.node_name == node.name
            ]
            node.pod_count = len(node.pods)
        return nodes

    async def get_node(self, node: str) -> NodeInfo:
        n = await self._k8s.get_node(self.name, node)
        if not n:
            raise NodeNotFoundError(self.name, node)
        await self._enrich_node_metrics(n)
        n.pods = [p for p in await self._k8s.list_pods(self.name) if p.node_name == n.name]
        n.pod_count = len(n.pods)
        return n

    async def _enrich_node_metrics(self, node: NodeInfo) -> None:
        cpu_util, mem_util = await asyncio.gather(
            self._metrics.get_node_cpu_utilization(self.name, node.name),
            self._metrics.get_node_memory_utilization(self.name, node.name),
        )
        node.utilization = ResourceUtilization(
            cpu_utilization_percent=cpu_util,
            memory_utilization_percent=mem_util,
        )

    # ─── Logs ────────────────────────────────────────────────────────────────

    async def get_pod_logs(
        self,
        namespace: str,
        pod: str,
        container: Optional[str] = None,
        lines: int = 100,
    ) -> List[LogEntry]:
        return await self._logs.get_pod_logs(self.name, namespace, pod, container, lines)

    async def stream_pod_logs(
        self,
        namespace: str,
        pod: str,
        container: Optional[str] = None,
        tail_lines: int = 50,
    ) -> AsyncIterator[LogEntry]:
        async for entry in self._logs.stream_pod_logs(
            self.name, namespace, pod, container, tail_lines=tail_lines
        ):
            yield entry

    # ─── Storage ─────────────────────────────────────────────────────────────

    async def get_storage(self, namespace: Optional[str] = None) -> List[TenantStorageInfo]:
        if namespace:
            return [await self._storage.get_tenant_storage(self.name, namespace)]
        return await self._storage.get_all_tenant_storage(self.name)
