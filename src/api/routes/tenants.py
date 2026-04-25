"""Tenant (namespace) API routes."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status

from src.api.dependencies import get_cluster_service
from src.core.exceptions import TenantNotFoundError
from src.core.models import TenantInfo
from src.services.cluster_service import ClusterService

router = APIRouter(prefix="/clusters/{cluster}/tenants", tags=["Tenants"])


@router.get("/", summary="List tenants in cluster")
async def list_tenants(
    svc: ClusterService = Depends(get_cluster_service),
) -> List[str]:
    """Return namespace names that are recognised as tenants in this cluster."""
    return await svc.list_tenant_names()


@router.get(
    "/{namespace}",
    response_model=TenantInfo,
    summary="Tenant detail with pod metrics",
)
async def get_tenant(
    namespace: str,
    svc: ClusterService = Depends(get_cluster_service),
) -> TenantInfo:
    """
    Return a complete view of one tenant (namespace), including:
    - All pods with CPU/memory requests, limits, and utilization
    - Replica counts per workload
    - Aggregated resource totals
    - EFS/NFS storage usage breakdown
    """
    try:
        return await svc.get_tenant(namespace)
    except TenantNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
