"""Kubernetes data collector using the official kubernetes Python client.

Implements KubernetesInterface.  One instance is created per monitored cluster;
the kubeconfig/context is loaded from clusters.yaml.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from kubernetes import client, config
from kubernetes.client.rest import ApiException

from src.core.exceptions import CollectorError
from src.core.interfaces import KubernetesInterface
from src.core.models import (
    ContainerInfo,
    NodeCondition,
    NodeInfo,
    PodInfo,
    PodPhase,
    ResourceRequirements,
)
from src.utils.logger import get_logger

log = get_logger(__name__)


def _parse_cpu(value: Optional[str]) -> Optional[float]:
    """Convert Kubernetes CPU strings to millicores (e.g. '500m' → 500, '2' → 2000)."""
    if not value:
        return None
    if value.endswith("m"):
        return float(value[:-1])
    return float(value) * 1000


def _parse_memory(value: Optional[str]) -> Optional[float]:
    """Convert Kubernetes memory strings to bytes."""
    if not value:
        return None
    units = {"Ki": 1024, "Mi": 1024**2, "Gi": 1024**3, "Ti": 1024**4, "k": 1000, "M": 1000**2, "G": 1000**3}
    match = re.match(r"^(\d+(?:\.\d+)?)([A-Za-z]*)$", value)
    if not match:
        return float(value)
    num, unit = float(match.group(1)), match.group(2)
    return num * units.get(unit, 1)


class KubernetesCollector(KubernetesInterface):

    def __init__(self, cluster_name: str, kubeconfig_path: str, context: str) -> None:
        self.cluster_name = cluster_name
        self._kubeconfig_path = kubeconfig_path
        self._context = context
        self._core_v1: Optional[client.CoreV1Api] = None
        self._apps_v1: Optional[client.AppsV1Api] = None

    # ─── Lifecycle ───────────────────────────────────────────────────────────

    async def connect(self) -> None:
        try:
            config.load_kube_config(
                config_file=self._kubeconfig_path,
                context=self._context,
            )
            self._core_v1 = client.CoreV1Api()
            self._apps_v1 = client.AppsV1Api()
            log.info("k8s.connected", cluster=self.cluster_name)
        except Exception as exc:
            raise CollectorError("kubernetes", str(exc)) from exc

    async def disconnect(self) -> None:
        self._core_v1 = None
        self._apps_v1 = None

    async def health_check(self) -> bool:
        try:
            self._core_v1.list_namespace(limit=1)
            return True
        except Exception:
            return False

    # ─── Namespaces ──────────────────────────────────────────────────────────

    async def list_namespaces(self, cluster: str) -> List[str]:
        try:
            resp = self._core_v1.list_namespace()
            return [ns.metadata.name for ns in resp.items]
        except ApiException as exc:
            raise CollectorError("kubernetes", f"list_namespaces: {exc}") from exc

    # ─── Pods ────────────────────────────────────────────────────────────────

    async def list_pods(
        self, cluster: str, namespace: Optional[str] = None
    ) -> List[PodInfo]:
        try:
            if namespace:
                resp = self._core_v1.list_namespaced_pod(namespace)
            else:
                resp = self._core_v1.list_pod_for_all_namespaces()
            return [self._to_pod_info(p) for p in resp.items]
        except ApiException as exc:
            raise CollectorError("kubernetes", f"list_pods: {exc}") from exc

    async def get_pod(
        self, cluster: str, namespace: str, pod: str
    ) -> Optional[PodInfo]:
        try:
            p = self._core_v1.read_namespaced_pod(pod, namespace)
            return self._to_pod_info(p)
        except ApiException as exc:
            if exc.status == 404:
                return None
            raise CollectorError("kubernetes", f"get_pod: {exc}") from exc

    def _to_pod_info(self, pod: client.V1Pod) -> PodInfo:
        meta = pod.metadata
        spec = pod.spec
        status = pod.status

        containers = []
        total_cpu_req = total_cpu_lim = total_mem_req = total_mem_lim = 0.0

        for c in (spec.containers or []):
            res = c.resources or client.V1ResourceRequirements()
            reqs = res.requests or {}
            lims = res.limits or {}
            cpu_req = _parse_cpu(reqs.get("cpu")) or 0.0
            cpu_lim = _parse_cpu(lims.get("cpu")) or 0.0
            mem_req = _parse_memory(reqs.get("memory")) or 0.0
            mem_lim = _parse_memory(lims.get("memory")) or 0.0
            total_cpu_req += cpu_req
            total_cpu_lim += cpu_lim
            total_mem_req += mem_req
            total_mem_lim += mem_lim

            cs_map: Dict[str, client.V1ContainerStatus] = {
                cs.name: cs for cs in (status.container_statuses or [])
            }
            cs = cs_map.get(c.name)
            containers.append(ContainerInfo(
                name=c.name,
                image=c.image or "",
                resources=ResourceRequirements(
                    cpu_request_millicores=cpu_req or None,
                    cpu_limit_millicores=cpu_lim or None,
                    memory_request_bytes=mem_req or None,
                    memory_limit_bytes=mem_lim or None,
                ),
                ready=cs.ready if cs else False,
                restart_count=cs.restart_count if cs else 0,
            ))

        owner_kind = owner_name = None
        for ref in (meta.owner_references or []):
            if ref.controller:
                owner_kind = ref.kind
                owner_name = ref.name
                break

        return PodInfo(
            name=meta.name,
            namespace=meta.namespace,
            cluster=self.cluster_name,
            node_name=spec.node_name,
            phase=PodPhase(status.phase or "Unknown"),
            containers=containers,
            labels=dict(meta.labels or {}),
            resources=ResourceRequirements(
                cpu_request_millicores=total_cpu_req or None,
                cpu_limit_millicores=total_cpu_lim or None,
                memory_request_bytes=total_mem_req or None,
                memory_limit_bytes=total_mem_lim or None,
            ),
            owner_kind=owner_kind,
            owner_name=owner_name,
            created_at=meta.creation_timestamp,
        )

    # ─── Replica count ───────────────────────────────────────────────────────

    async def get_replica_count(
        self, cluster: str, namespace: str, owner_kind: str, owner_name: str
    ) -> Optional[int]:
        try:
            if owner_kind == "Deployment":
                d = self._apps_v1.read_namespaced_deployment(owner_name, namespace)
                return d.spec.replicas
            if owner_kind == "StatefulSet":
                s = self._apps_v1.read_namespaced_stateful_set(owner_name, namespace)
                return s.spec.replicas
            if owner_kind == "ReplicaSet":
                r = self._apps_v1.read_namespaced_replica_set(owner_name, namespace)
                return r.spec.replicas
            return None
        except ApiException:
            return None

    # ─── Nodes ───────────────────────────────────────────────────────────────

    async def list_nodes(self, cluster: str) -> List[NodeInfo]:
        try:
            resp = self._core_v1.list_node()
            return [self._to_node_info(n) for n in resp.items]
        except ApiException as exc:
            raise CollectorError("kubernetes", f"list_nodes: {exc}") from exc

    async def get_node(self, cluster: str, node: str) -> Optional[NodeInfo]:
        try:
            n = self._core_v1.read_node(node)
            return self._to_node_info(n)
        except ApiException as exc:
            if exc.status == 404:
                return None
            raise CollectorError("kubernetes", f"get_node: {exc}") from exc

    def _to_node_info(self, node: client.V1Node) -> NodeInfo:
        meta = node.metadata
        status = node.status

        cap = status.capacity or {}
        alloc = status.allocatable or {}

        roles = [
            k.split("/")[-1]
            for k in (meta.labels or {})
            if k.startswith("node-role.kubernetes.io/")
        ]

        conditions = [
            NodeCondition(
                type=c.type,
                status=c.status,
                message=c.message,
                last_transition=c.last_transition_time,
            )
            for c in (status.conditions or [])
        ]

        ready_status = next(
            (c.status for c in conditions if c.type == "Ready"), "Unknown"
        )

        return NodeInfo(
            name=meta.name,
            cluster=self.cluster_name,
            status="Ready" if ready_status == "True" else "NotReady",
            roles=roles,
            capacity=ResourceRequirements(
                cpu_request_millicores=_parse_cpu(cap.get("cpu")),
                memory_request_bytes=_parse_memory(cap.get("memory")),
            ),
            allocatable=ResourceRequirements(
                cpu_request_millicores=_parse_cpu(alloc.get("cpu")),
                memory_request_bytes=_parse_memory(alloc.get("memory")),
            ),
            labels=dict(meta.labels or {}),
            conditions=conditions,
        )
