"""EFS/NFS storage API routes."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends

from src.api.dependencies import get_cluster_service
from src.core.models import TenantStorageInfo
from src.services.cluster_service import ClusterService

router = APIRouter(prefix="/clusters/{cluster}/storage", tags=["Storage"])


@router.get(
    "/",
    response_model=List[TenantStorageInfo],
    summary="Storage usage for all tenants",
)
async def list_storage(
    svc: ClusterService = Depends(get_cluster_service),
) -> List[TenantStorageInfo]:
    """
    Return EFS/NFS storage breakdown for every tenant in the cluster.

    Each entry shows:
    - Per-PVC capacity, used bytes, available bytes, and utilization %
    - Tenant-level totals and overall utilization %
    - Storage class and volume type (EFS / NFS)
    """
    return await svc.get_storage()


@router.get(
    "/{namespace}",
    response_model=TenantStorageInfo,
    summary="Storage usage for one tenant",
)
async def get_tenant_storage(
    namespace: str,
    svc: ClusterService = Depends(get_cluster_service),
) -> TenantStorageInfo:
    """Return EFS/NFS storage breakdown for a single tenant/namespace."""
    results = await svc.get_storage(namespace)
    return results[0]
