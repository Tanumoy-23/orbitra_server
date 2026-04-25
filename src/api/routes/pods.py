"""Pod API routes."""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.api.dependencies import get_cluster_service
from src.core.exceptions import PodNotFoundError
from src.core.models import PodInfo
from src.services.cluster_service import ClusterService

router = APIRouter(prefix="/clusters/{cluster}", tags=["Pods"])


@router.get(
    "/pods",
    response_model=List[PodInfo],
    summary="List all pods across all namespaces",
)
async def list_all_pods(
    svc: ClusterService = Depends(get_cluster_service),
) -> List[PodInfo]:
    """Return all pods in the cluster with their CPU/memory metrics."""
    return await svc.list_pods()


@router.get(
    "/tenants/{namespace}/pods",
    response_model=List[PodInfo],
    summary="List pods in a tenant namespace",
)
async def list_tenant_pods(
    namespace: str,
    svc: ClusterService = Depends(get_cluster_service),
) -> List[PodInfo]:
    """Return pods for a specific tenant/namespace with metrics."""
    return await svc.list_pods(namespace)


@router.get(
    "/tenants/{namespace}/pods/{pod}",
    response_model=PodInfo,
    summary="Get a single pod",
)
async def get_pod(
    namespace: str,
    pod: str,
    svc: ClusterService = Depends(get_cluster_service),
) -> PodInfo:
    """
    Return a single pod with:
    - CPU/memory requests and limits per container
    - Real-time utilization from Prometheus
    - Owner workload replica count
    """
    try:
        return await svc.get_pod(namespace, pod)
    except PodNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
