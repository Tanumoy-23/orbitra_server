"""Cluster-level API routes."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends

from src.api.dependencies import get_cluster_service, get_registry
from src.core.models import ClusterInfo
from src.services.cluster_service import ClusterService
from src.services.registry import ServiceRegistry

router = APIRouter(prefix="/clusters", tags=["Clusters"])


@router.get("/", summary="List all registered clusters")
async def list_clusters(registry: ServiceRegistry = Depends(get_registry)) -> List[str]:
    """Return the names of all clusters registered in clusters.yaml."""
    return registry.list_clusters()


@router.get(
    "/{cluster}",
    response_model=ClusterInfo,
    summary="Full cluster snapshot",
)
async def get_cluster(
    svc: ClusterService = Depends(get_cluster_service),
) -> ClusterInfo:
    """
    Return a complete snapshot of the cluster including:
    - All tenants with their pods and resource usage
    - All nodes with their metrics
    - Cluster-level CPU/memory utilization summary
    """
    return await svc.get_cluster_info()
