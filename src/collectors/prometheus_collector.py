"""Prometheus metrics collector using the HTTP API.

Implements MetricsInterface. Each cluster has its own Prometheus URL from
clusters.yaml; this collector is instantiated once per cluster.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import httpx

from src.core.exceptions import CollectorError
from src.core.interfaces import MetricsInterface
from src.utils.logger import get_logger

log = get_logger(__name__)


def _first_value(result: List[Dict[str, Any]]) -> Optional[float]:
    """Extract the first scalar value from a Prometheus instant query result."""
    if not result:
        return None
    try:
        return float(result[0]["value"][1])
    except (KeyError, IndexError, ValueError):
        return None


class PrometheusCollector(MetricsInterface):

    def __init__(
        self,
        cluster_name: str,
        prometheus_url: str,
        timeout_seconds: int = 30,
    ) -> None:
        self.cluster_name = cluster_name
        self._url = prometheus_url.rstrip("/")
        self._timeout = timeout_seconds
        self._client: Optional[httpx.AsyncClient] = None

    # ─── Lifecycle ───────────────────────────────────────────────────────────

    async def connect(self) -> None:
        self._client = httpx.AsyncClient(
            base_url=self._url,
            timeout=self._timeout,
        )
        log.info("prometheus.connected", cluster=self.cluster_name, url=self._url)

    async def disconnect(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def health_check(self) -> bool:
        try:
            resp = await self._client.get("/-/healthy")
            return resp.status_code == 200
        except Exception:
            return False

    # ─── Raw query ───────────────────────────────────────────────────────────

    async def instant_query(self, cluster: str, promql: str) -> List[Dict[str, Any]]:
        try:
            resp = await self._client.get(
                "/api/v1/query", params={"query": promql}
            )
            resp.raise_for_status()
            body = resp.json()
            return body.get("data", {}).get("result", [])
        except httpx.HTTPError as exc:
            raise CollectorError("prometheus", f"query failed: {exc}") from exc

    # ─── Pod metrics ─────────────────────────────────────────────────────────

    async def get_pod_cpu_utilization(
        self, cluster: str, namespace: str, pod: str
    ) -> Optional[float]:
        q = (
            f"round("
            f"  sum by (pod, namespace) ("
            f"    rate(container_cpu_usage_seconds_total{{"
            f"      namespace=\"{namespace}\", pod=\"{pod}\","
            f"      container!=\"POD\", container!=\"\""
            f"    }}[5m])"
            f"  ) * 1000 /"
            f"  sum by (pod, namespace) ("
            f"    kube_pod_container_resource_limits{{"
            f"      namespace=\"{namespace}\", pod=\"{pod}\","
            f"      resource=\"cpu\""
            f"    }}"
            f"  ) * 1000 * 100"
            f", 0.01)"
        )
        return _first_value(await self.instant_query(cluster, q))

    async def get_pod_memory_utilization(
        self, cluster: str, namespace: str, pod: str
    ) -> Optional[float]:
        q = (
            f"round("
            f"  sum by (pod, namespace) ("
            f"    container_memory_working_set_bytes{{"
            f"      namespace=\"{namespace}\", pod=\"{pod}\","
            f"      container!=\"POD\", container!=\"\""
            f"    }}"
            f"  ) /"
            f"  sum by (pod, namespace) ("
            f"    kube_pod_container_resource_limits{{"
            f"      namespace=\"{namespace}\", pod=\"{pod}\","
            f"      resource=\"memory\""
            f"    }}"
            f"  ) * 100"
            f", 0.01)"
        )
        return _first_value(await self.instant_query(cluster, q))

    async def get_pod_cpu_used_millicores(
        self, cluster: str, namespace: str, pod: str
    ) -> Optional[float]:
        q = (
            f"sum by (pod, namespace) ("
            f"  rate(container_cpu_usage_seconds_total{{"
            f"    namespace=\"{namespace}\", pod=\"{pod}\","
            f"    container!=\"POD\", container!=\"\""
            f"  }}[5m])"
            f") * 1000"
        )
        return _first_value(await self.instant_query(cluster, q))

    async def get_pod_memory_used_bytes(
        self, cluster: str, namespace: str, pod: str
    ) -> Optional[float]:
        q = (
            f"sum by (pod, namespace) ("
            f"  container_memory_working_set_bytes{{"
            f"    namespace=\"{namespace}\", pod=\"{pod}\","
            f"    container!=\"POD\", container!=\"\""
            f"  }}"
            f")"
        )
        return _first_value(await self.instant_query(cluster, q))

    # ─── Node metrics ────────────────────────────────────────────────────────

    async def get_node_cpu_utilization(
        self, cluster: str, node: str
    ) -> Optional[float]:
        q = (
            f"round("
            f"  (1 - avg by (instance) ("
            f"    rate(node_cpu_seconds_total{{mode=\"idle\", instance=~\"{node}.*\"}}[5m])"
            f"  )) * 100"
            f", 0.01)"
        )
        return _first_value(await self.instant_query(cluster, q))

    async def get_node_memory_utilization(
        self, cluster: str, node: str
    ) -> Optional[float]:
        q = (
            f"round("
            f"  (1 - node_memory_MemAvailable_bytes{{instance=~\"{node}.*\"}} /"
            f"  node_memory_MemTotal_bytes{{instance=~\"{node}.*\"}}) * 100"
            f", 0.01)"
        )
        return _first_value(await self.instant_query(cluster, q))

    # ─── Cluster metrics ─────────────────────────────────────────────────────

    async def get_cluster_cpu_utilization(self, cluster: str) -> Optional[float]:
        q = "round((1 - avg(rate(node_cpu_seconds_total{mode=\"idle\"}[5m]))) * 100, 0.01)"
        return _first_value(await self.instant_query(cluster, q))

    async def get_cluster_memory_utilization(self, cluster: str) -> Optional[float]:
        q = (
            "round("
            "  (1 - sum(node_memory_MemAvailable_bytes) /"
            "  sum(node_memory_MemTotal_bytes)) * 100"
            ", 0.01)"
        )
        return _first_value(await self.instant_query(cluster, q))
