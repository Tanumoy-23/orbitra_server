"""Log API routes — batch retrieval and live SSE streaming."""
from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator, List, Optional

from fastapi import APIRouter, Depends, Query, Request
from sse_starlette.sse import EventSourceResponse

from src.api.dependencies import get_cluster_service
from src.core.models import LogEntry
from src.services.cluster_service import ClusterService
from src.utils.logger import get_logger

log = get_logger(__name__)

router = APIRouter(prefix="/clusters/{cluster}", tags=["Logs"])

# How often to send a no-op heartbeat so proxies don't close an idle connection
_HEARTBEAT_INTERVAL = 15   # seconds


@router.get(
    "/tenants/{namespace}/pods/{pod}/logs",
    response_model=List[LogEntry],
    summary="Fetch recent pod logs (batch)",
)
async def get_pod_logs(
    namespace: str,
    pod: str,
    container: Optional[str] = Query(None, description="Filter to a specific container"),
    lines: int = Query(100, ge=1, le=5000, description="Number of log lines to return"),
    svc: ClusterService = Depends(get_cluster_service),
) -> List[LogEntry]:
    """Return the most recent *lines* log lines for a pod from OpenSearch."""
    return await svc.get_pod_logs(namespace, pod, container=container, lines=lines)


@router.get(
    "/tenants/{namespace}/pods/{pod}/logs/stream",
    summary="Live-stream pod logs via SSE",
    response_class=EventSourceResponse,
)
async def stream_pod_logs(
    request: Request,
    namespace: str,
    pod: str,
    container: Optional[str] = Query(None, description="Filter to a specific container"),
    tail: int = Query(50, ge=0, le=500, description="Lines to send immediately on connect"),
    svc: ClusterService = Depends(get_cluster_service),
) -> EventSourceResponse:
    """
    **Live log stream via Server-Sent Events (SSE).**

    - On connect: immediately sends the last `tail` lines (default 50) so the
      viewer is not blank.
    - Then: polls OpenSearch every 2 seconds and pushes only **new** lines.
    - Heartbeat: sends a `ping` event every 15 seconds to keep the connection
      alive through proxies and load balancers.
    - Disconnect: when the browser closes the tab / navigates away, the
      generator detects it and stops polling OpenSearch.

    **Connect from a browser:**
    ```js
    const es = new EventSource('/clusters/c/tenants/ns/pods/my-pod/logs/stream');
    es.addEventListener('log',  e => appendLine(JSON.parse(e.data)));
    es.addEventListener('ping', e => console.debug('heartbeat'));
    es.onerror = () => es.close();
    ```

    **Connect from curl:**
    ```bash
    curl -N "http://localhost:8000/clusters/c/tenants/ns/pods/my-pod/logs/stream"
    ```

    Each `log` event data is a JSON-encoded `LogEntry`.
    """
    async def event_generator() -> AsyncIterator[dict]:
        log.info(
            "log_stream.start",
            cluster=svc.name, namespace=namespace, pod=pod, tail=tail,
        )
        last_heartbeat = asyncio.get_event_loop().time()

        try:
            async for entry in svc.stream_pod_logs(
                namespace, pod, container=container, tail_lines=tail
            ):
                # Stop if the client disconnected
                if await request.is_disconnected():
                    log.info("log_stream.client_disconnected", pod=pod)
                    break

                yield {
                    "event": "log",
                    "data": json.dumps(
                        entry.model_dump(mode="json"), default=str
                    ),
                }

                # Send heartbeat if enough time has passed
                now = asyncio.get_event_loop().time()
                if now - last_heartbeat >= _HEARTBEAT_INTERVAL:
                    yield {"event": "ping", "data": ""}
                    last_heartbeat = now

        except asyncio.CancelledError:
            pass   # client disconnected mid-stream
        finally:
            log.info("log_stream.end", pod=pod)

    return EventSourceResponse(event_generator())
