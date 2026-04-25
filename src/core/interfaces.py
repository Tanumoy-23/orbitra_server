"""Abstract interfaces for all pluggable components.

Every concrete collector or MCP client must implement the interface defined
here. This keeps the API layer decoupled from any specific backend technology.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import AsyncIterator, List, Optional

from .models import (
    ClusterInfo,
    LogEntry,
    NodeInfo,
    PodInfo,
    TenantInfo,
    TenantStorageInfo,
)


# ─── Base ────────────────────────────────────────────────────────────────────

class BaseConnector(ABC):
    """Lifecycle contract shared by all connectors."""

    @abstractmethod
    async def connect(self) -> None:
        """Open connection / warm up the client."""

    @abstractmethod
    async def disconnect(self) -> None:
        """Close connection and release resources."""

    @abstractmethod
    async def health_check(self) -> bool:
        """Return True if the upstream is reachable and healthy."""


# ─── Kubernetes ──────────────────────────────────────────────────────────────

class KubernetesInterface(BaseConnector):
    """Contract for Kubernetes data collection."""

    @abstractmethod
    async def list_pods(
        self,
        cluster: str,
        namespace: Optional[str] = None,
    ) -> List[PodInfo]:
        """Return all pods in *namespace*, or all namespaces if None."""

    @abstractmethod
    async def get_pod(self, cluster: str, namespace: str, pod: str) -> Optional[PodInfo]:
        """Return a single pod or None if not found."""

    @abstractmethod
    async def list_nodes(self, cluster: str) -> List[NodeInfo]:
        """Return all nodes in the cluster."""

    @abstractmethod
    async def get_node(self, cluster: str, node: str) -> Optional[NodeInfo]:
        """Return a single node or None."""

    @abstractmethod
    async def list_namespaces(self, cluster: str) -> List[str]:
        """Return namespace names (used for tenant discovery)."""

    @abstractmethod
    async def get_replica_count(
        self,
        cluster: str,
        namespace: str,
        owner_kind: str,
        owner_name: str,
    ) -> Optional[int]:
        """Return the desired replica count for a workload owner."""


# ─── Metrics (Prometheus) ────────────────────────────────────────────────────

class MetricsInterface(BaseConnector):
    """Contract for Prometheus metrics collection."""

    @abstractmethod
    async def instant_query(self, cluster: str, promql: str) -> list:
        """Run an instant PromQL query; return raw result vector."""

    @abstractmethod
    async def get_pod_cpu_utilization(
        self, cluster: str, namespace: str, pod: str
    ) -> Optional[float]:
        """CPU utilization percent for a single pod."""

    @abstractmethod
    async def get_pod_memory_utilization(
        self, cluster: str, namespace: str, pod: str
    ) -> Optional[float]:
        """Memory utilization percent for a single pod."""

    @abstractmethod
    async def get_pod_cpu_used_millicores(
        self, cluster: str, namespace: str, pod: str
    ) -> Optional[float]:
        """Actual CPU usage in millicores for a single pod."""

    @abstractmethod
    async def get_pod_memory_used_bytes(
        self, cluster: str, namespace: str, pod: str
    ) -> Optional[float]:
        """Actual memory usage in bytes for a single pod."""

    @abstractmethod
    async def get_node_cpu_utilization(
        self, cluster: str, node: str
    ) -> Optional[float]:
        """CPU utilization percent for a single node."""

    @abstractmethod
    async def get_node_memory_utilization(
        self, cluster: str, node: str
    ) -> Optional[float]:
        """Memory utilization percent for a single node."""

    @abstractmethod
    async def get_cluster_cpu_utilization(self, cluster: str) -> Optional[float]:
        """Cluster-wide CPU utilization percent."""

    @abstractmethod
    async def get_cluster_memory_utilization(self, cluster: str) -> Optional[float]:
        """Cluster-wide memory utilization percent."""


# ─── Logs (OpenSearch) ───────────────────────────────────────────────────────

class LogsInterface(BaseConnector):
    """Contract for log retrieval and streaming."""

    @abstractmethod
    async def get_pod_logs(
        self,
        cluster: str,
        namespace: str,
        pod: str,
        container: Optional[str] = None,
        lines: int = 100,
    ) -> List[LogEntry]:
        """Fetch the most recent *lines* log entries for a pod."""

    @abstractmethod
    async def stream_pod_logs(
        self,
        cluster: str,
        namespace: str,
        pod: str,
        container: Optional[str] = None,
        tail_lines: int = 50,
    ) -> AsyncIterator[LogEntry]:
        """Async-generator that yields log entries as they arrive.

        Must first yield the last `tail_lines` entries so the viewer is not
        blank on connect, then continuously yield new entries only.
        """


# ─── Storage ─────────────────────────────────────────────────────────────────

class StorageInterface(BaseConnector):
    """Contract for EFS/NFS storage monitoring."""

    @abstractmethod
    async def get_tenant_storage(
        self, cluster: str, namespace: str
    ) -> TenantStorageInfo:
        """Return storage breakdown for a single tenant/namespace."""

    @abstractmethod
    async def get_all_tenant_storage(
        self, cluster: str
    ) -> List[TenantStorageInfo]:
        """Return storage breakdown for every namespace in the cluster."""
