"""Node API routes."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status

from src.api.dependencies import get_cluster_service
from src.core.exceptions import NodeNotFoundError
from src.core.models import NodeInfo
from src.services.cluster_service import ClusterService

router = APIRouter(prefix="/clusters/{cluster}/nodes", tags=["Nodes"])


@router.get(
    "/",
    response_model=List[NodeInfo],
    summary="List all nodes",
)
async def list_nodes(
    svc: ClusterService = Depends(get_cluster_service),
) -> List[NodeInfo]:
    """
    Return all nodes in the cluster with:
    - Capacity and allocatable CPU/memory
    - Real-time CPU/memory utilization
    - List of pods scheduled on each node
    - Node health conditions
    """
    return await svc.list_nodes()


@router.get(
    "/{node}",
    response_model=NodeInfo,
    summary="Get a single node",
)
async def get_node(
    node: str,
    svc: ClusterService = Depends(get_cluster_service),
) -> NodeInfo:
    """Return a single node with full metrics and pod list."""
    try:
        return await svc.get_node(node)
    except NodeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
