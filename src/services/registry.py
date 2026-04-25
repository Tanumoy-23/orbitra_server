"""Service registry — builds and holds one ClusterService per cluster.

All heavy imports (kubernetes, opensearch-py, etc.) are deferred to inside
build() so that mock_mode can start without those packages installed.
"""
from __future__ import annotations

from typing import Dict, List

from src.core.exceptions import ClusterNotFoundError
from src.utils.logger import get_logger

log = get_logger(__name__)


class ServiceRegistry:

    def __init__(self) -> None:
        self._services: Dict[str, "ClusterService"] = {}  # noqa: F821

    async def build(self, clusters_cfg, mcp_cfg, mcp_manager, timeout: int = 30) -> None:
        # Heavy imports deferred here — not needed in mock mode
        from src.collectors.kubernetes_collector import KubernetesCollector
        from src.collectors.opensearch_collector import OpenSearchCollector
        from src.collectors.prometheus_collector import PrometheusCollector
        from src.collectors.storage_collector import StorageCollector
        from src.mcp.kubernetes_mcp import KubernetesMCPCollector
        from src.mcp.opensearch_mcp import OpenSearchMCPCollector
        from src.mcp.prometheus_mcp import PrometheusMCPCollector
        from src.services.cluster_service import ClusterService

        os_cfg = mcp_cfg.opensearch_direct

        for cluster in clusters_cfg.clusters:
            try:
                direct_k8s = KubernetesCollector(
                    cluster.name, cluster.kubeconfig_path, cluster.context
                )
                await direct_k8s.connect()

                direct_prom = PrometheusCollector(
                    cluster.name, cluster.prometheus_url, timeout
                )
                await direct_prom.connect()

                direct_os = OpenSearchCollector(
                    url=os_cfg.url,
                    username=os_cfg.username,
                    password=os_cfg.password,
                    index_pattern=os_cfg.index_patterns.get("logs", "logs-*"),
                    verify_ssl=os_cfg.verify_ssl,
                )
                await direct_os.connect()

                k8s     = KubernetesMCPCollector(direct_k8s, mcp_manager.kubernetes)
                prom    = PrometheusMCPCollector(direct_prom, mcp_manager.prometheus)
                logs    = OpenSearchMCPCollector(direct_os, mcp_manager.opensearch)

                efs_classes = [sc for sc in cluster.storage_classes if "efs" in sc.lower()]
                nfs_classes = [sc for sc in cluster.storage_classes if "nfs" in sc.lower()]
                storage = StorageCollector(
                    cluster_name=cluster.name,
                    k8s_core_v1=direct_k8s._core_v1,
                    prometheus_collector=direct_prom,
                    efs_storage_classes=efs_classes,
                    nfs_storage_classes=nfs_classes,
                )

                self._services[cluster.name] = ClusterService(
                    config=cluster, k8s=k8s, metrics=prom, logs=logs, storage=storage,
                )
                log.info("registry.cluster_registered", cluster=cluster.name)
            except Exception as exc:
                log.error("registry.cluster_failed", cluster=cluster.name, error=str(exc))

    def get(self, cluster_name: str):
        svc = self._services.get(cluster_name)
        if not svc:
            raise ClusterNotFoundError(cluster_name)
        return svc

    def list_clusters(self) -> List[str]:
        return list(self._services.keys())

    def all(self) -> list:
        return list(self._services.values())
