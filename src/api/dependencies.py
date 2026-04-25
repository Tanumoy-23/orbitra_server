"""FastAPI dependency providers."""
from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status

from src.core.exceptions import ClusterNotFoundError


def get_registry(request: Request):
    return request.app.state.registry


def get_cluster_service(
    cluster: str,
    registry=Depends(get_registry),
):
    try:
        return registry.get(cluster)
    except ClusterNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
