"""EFS/NFS storage collector.

Queries Prometheus for kubelet volume stats and the Kubernetes API for PVC
metadata.  Implements StorageInterface.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from kubernetes import client
from kubernetes.client.rest import ApiException

from src.core.exceptions import CollectorError
from src.core.interfaces import StorageInterface
from src.core.models import PVCInfo, StorageType, TenantStorageInfo
from src.utils.logger import get_logger

log = get_logger(__name__)

_STORAGE_CLASS_TYPE: Dict[str, StorageType] = {}   # populated from clusters config


def _detect_storage_type(storage_class: str, known_efs: list, known_nfs: list) -> StorageType:
    if storage_class in known_efs:
        return StorageType.EFS
    if storage_class in known_nfs:
        return StorageType.NFS
    return StorageType.OTHER


class StorageCollector(StorageInterface):

    def __init__(
        self,
        cluster_name: str,
        k8s_core_v1: client.CoreV1Api,
        prometheus_collector: "PrometheusCollector",  # noqa: F821
        efs_storage_classes: Optional[List[str]] = None,
        nfs_storage_classes: Optional[List[str]] = None,
    ) -> None:
        self.cluster_name = cluster_name
        self._core_v1 = k8s_core_v1
        self._prom = prometheus_collector
        self._efs_classes = efs_storage_classes or []
        self._nfs_classes = nfs_storage_classes or []

    async def connect(self) -> None:
        pass   # uses injected clients

    async def disconnect(self) -> None:
        pass

    async def health_check(self) -> bool:
        return await self._prom.health_check()

    # ─── Public interface ────────────────────────────────────────────────────

    async def get_tenant_storage(
        self, cluster: str, namespace: str
    ) -> TenantStorageInfo:
        pvcs = await self._list_pvcs(namespace)
        if not pvcs:
            return TenantStorageInfo(namespace=namespace, cluster=cluster)

        for pvc in pvcs:
            await self._enrich_pvc_metrics(pvc)

        total_cap = sum(p.capacity_bytes or 0 for p in pvcs)
        total_used = sum(p.used_bytes or 0 for p in pvcs)
        util = (total_used / total_cap * 100) if total_cap > 0 else None

        return TenantStorageInfo(
            namespace=namespace,
            cluster=cluster,
            pvcs=pvcs,
            total_capacity_bytes=total_cap,
            total_used_bytes=total_used,
            total_utilization_percent=round(util, 2) if util is not None else None,
        )

    async def get_all_tenant_storage(self, cluster: str) -> List[TenantStorageInfo]:
        try:
            resp = self._core_v1.list_persistent_volume_claim_for_all_namespaces()
            namespaces = list({pvc.metadata.namespace for pvc in resp.items})
        except ApiException as exc:
            raise CollectorError("storage", f"list all PVCs: {exc}") from exc

        results = []
        for ns in namespaces:
            try:
                info = await self.get_tenant_storage(cluster, ns)
                results.append(info)
            except Exception as exc:
                log.warning("storage.tenant_error", namespace=ns, error=str(exc))
        return results

    # ─── Helpers ─────────────────────────────────────────────────────────────

    async def _list_pvcs(self, namespace: str) -> List[PVCInfo]:
        try:
            resp = self._core_v1.list_namespaced_persistent_volume_claim(namespace)
        except ApiException as exc:
            raise CollectorError("storage", f"list_pvcs({namespace}): {exc}") from exc

        pvcs = []
        for item in resp.items:
            meta = item.metadata
            spec = item.spec
            sc = spec.storage_class_name or ""
            pvcs.append(PVCInfo(
                name=meta.name,
                namespace=meta.namespace,
                cluster=self.cluster_name,
                storage_class=sc,
                storage_type=_detect_storage_type(sc, self._efs_classes, self._nfs_classes),
                pv_name=spec.volume_name,
            ))
        return pvcs

    async def _enrich_pvc_metrics(self, pvc: PVCInfo) -> None:
        """Fetch kubelet volume stats for a single PVC from Prometheus."""
        ns, name = pvc.namespace, pvc.name
        queries = {
            "capacity": (
                f"kubelet_volume_stats_capacity_bytes{{"
                f"namespace=\"{ns}\", persistentvolumeclaim=\"{name}\"}}"
            ),
            "used": (
                f"kubelet_volume_stats_used_bytes{{"
                f"namespace=\"{ns}\", persistentvolumeclaim=\"{name}\"}}"
            ),
            "available": (
                f"kubelet_volume_stats_available_bytes{{"
                f"namespace=\"{ns}\", persistentvolumeclaim=\"{name}\"}}"
            ),
        }
        try:
            for key, q in queries.items():
                result = await self._prom.instant_query(self.cluster_name, q)
                if result:
                    value = float(result[0]["value"][1])
                    if key == "capacity":
                        pvc.capacity_bytes = value
                    elif key == "used":
                        pvc.used_bytes = value
                    elif key == "available":
                        pvc.available_bytes = value

            if pvc.capacity_bytes and pvc.used_bytes:
                pvc.utilization_percent = round(
                    pvc.used_bytes / pvc.capacity_bytes * 100, 2
                )
        except Exception as exc:
            log.warning("storage.metrics_error", pvc=name, error=str(exc))
