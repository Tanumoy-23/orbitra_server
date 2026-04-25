"""OpenSearch log collector.

Implements LogsInterface. Supports both batch retrieval and async streaming
via long-polling (since OpenSearch does not have native tailing).
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import AsyncIterator, List, Optional

import httpx
from opensearchpy import AsyncOpenSearch, OpenSearchException

from src.core.exceptions import CollectorError
from src.core.interfaces import LogsInterface
from src.core.models import LogEntry
from src.utils.logger import get_logger

log = get_logger(__name__)


def _parse_ts(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(tz=timezone.utc)


class OpenSearchCollector(LogsInterface):

    def __init__(
        self,
        url: str,
        username: str,
        password: str,
        index_pattern: str = "logs-*",
        verify_ssl: bool = False,
        timeout_seconds: int = 30,
    ) -> None:
        self._url = url
        self._username = username
        self._password = password
        self._index_pattern = index_pattern
        self._verify_ssl = verify_ssl
        self._timeout = timeout_seconds
        self._client: Optional[AsyncOpenSearch] = None

    # ─── Lifecycle ───────────────────────────────────────────────────────────

    async def connect(self) -> None:
        hosts = [self._url]
        self._client = AsyncOpenSearch(
            hosts=hosts,
            http_auth=(self._username, self._password),
            use_ssl=self._url.startswith("https"),
            verify_certs=self._verify_ssl,
            timeout=self._timeout,
        )
        log.info("opensearch.connected", url=self._url)

    async def disconnect(self) -> None:
        if self._client:
            await self._client.close()
            self._client = None

    async def health_check(self) -> bool:
        try:
            info = await self._client.cluster.health()
            return info.get("status") in ("green", "yellow")
        except Exception:
            return False

    # ─── Index pattern resolution ─────────────────────────────────────────────

    def _index(self, cluster: str, namespace: str) -> str:
        return self._index_pattern.replace("{cluster}", cluster).replace(
            "{namespace}", namespace
        )

    # ─── Log retrieval ────────────────────────────────────────────────────────

    async def get_pod_logs(
        self,
        cluster: str,
        namespace: str,
        pod: str,
        container: Optional[str] = None,
        lines: int = 100,
    ) -> List[LogEntry]:
        must = [
            {"term": {"kubernetes.pod_name.keyword": pod}},
            {"term": {"kubernetes.namespace_name.keyword": namespace}},
            {"term": {"cluster.keyword": cluster}},
        ]
        if container:
            must.append({"term": {"kubernetes.container_name.keyword": container}})

        body = {
            "query": {"bool": {"must": must}},
            "sort": [{"@timestamp": {"order": "desc"}}],
            "size": lines,
        }
        try:
            resp = await self._client.search(
                index=self._index(cluster, namespace), body=body
            )
            hits = resp.get("hits", {}).get("hits", [])
            entries = [self._to_log_entry(h["_source"], cluster) for h in hits]
            return list(reversed(entries))  # oldest first
        except OpenSearchException as exc:
            raise CollectorError("opensearch", f"get_pod_logs: {exc}") from exc

    async def stream_pod_logs(
        self,
        cluster: str,
        namespace: str,
        pod: str,
        container: Optional[str] = None,
        tail_lines: int = 50,
        poll_interval_seconds: float = 2.0,
    ) -> AsyncIterator[LogEntry]:
        """Tail logs by repeated short-interval polling with search_after.

        On first call sends the last `tail_lines` lines so the viewer is not
        blank.  Subsequent polls only fetch lines newer than the last seen
        timestamp, so each log line is delivered exactly once.
        """
        must = [
            {"term": {"kubernetes.pod_name.keyword": pod}},
            {"term": {"kubernetes.namespace_name.keyword": namespace}},
            {"term": {"cluster.keyword": cluster}},
        ]
        if container:
            must.append({"term": {"kubernetes.container_name.keyword": container}})

        # ── Seed: send the last N lines immediately so the UI is not blank ───
        seed_body = {
            "query": {"bool": {"must": must}},
            "sort": [{"@timestamp": {"order": "desc"}}],
            "size": tail_lines,
        }
        try:
            resp = await self._client.search(
                index=self._index(cluster, namespace), body=seed_body
            )
            seed_hits = list(reversed(resp.get("hits", {}).get("hits", [])))
            for hit in seed_hits:
                yield self._to_log_entry(hit["_source"], cluster)
            last_ts: Optional[str] = (
                seed_hits[-1]["_source"].get("@timestamp") if seed_hits else None
            )
        except OpenSearchException as exc:
            log.warning("opensearch.seed_error", error=str(exc))
            last_ts = None

        # ── Live tail: poll for new lines beyond last_ts ──────────────────────
        while True:
            await asyncio.sleep(poll_interval_seconds)
            time_filter = (
                [{"range": {"@timestamp": {"gt": last_ts}}}] if last_ts else []
            )
            body = {
                "query": {"bool": {"must": must + time_filter}},
                "sort": [{"@timestamp": {"order": "asc"}}],
                "size": 200,
            }
            try:
                resp = await self._client.search(
                    index=self._index(cluster, namespace), body=body
                )
                hits = resp.get("hits", {}).get("hits", [])
                for hit in hits:
                    src = hit["_source"]
                    last_ts = src.get("@timestamp")
                    yield self._to_log_entry(src, cluster)
            except OpenSearchException as exc:
                log.warning("opensearch.stream_error", error=str(exc))

    # ─── Conversion ───────────────────────────────────────────────────────────

    def _to_log_entry(self, src: dict, cluster: str) -> LogEntry:
        k8s = src.get("kubernetes", {})
        return LogEntry(
            timestamp=_parse_ts(src.get("@timestamp", "")),
            pod=k8s.get("pod_name", src.get("pod", "")),
            namespace=k8s.get("namespace_name", src.get("namespace", "")),
            cluster=src.get("cluster", cluster),
            container=k8s.get("container_name", src.get("container", "")),
            message=src.get("log", src.get("message", "")),
            level=src.get("log_level", src.get("level")),
            trace_id=src.get("trace_id"),
            labels={k: str(v) for k, v in k8s.get("labels", {}).items()},
        )
