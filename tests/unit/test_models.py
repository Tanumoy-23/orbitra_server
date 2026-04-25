"""Unit tests for domain models."""
import pytest
from src.core.models import (
    PodInfo, PodPhase, ResourceRequirements, ResourceUtilization,
    NodeInfo, TenantInfo, ClusterInfo, ClusterSummary, LogEntry,
)
from datetime import datetime, timezone


def test_pod_info_defaults():
    pod = PodInfo(name="my-pod", namespace="ns", cluster="c1", phase=PodPhase.RUNNING)
    assert pod.containers == []
    assert pod.labels == {}
    assert pod.utilization is None


def test_resource_requirements_all_none():
    r = ResourceRequirements()
    assert r.cpu_request_millicores is None
    assert r.memory_limit_bytes is None


def test_tenant_info_aggregation():
    tenant = TenantInfo(
        name="team-a",
        namespace="team-a",
        cluster="c1",
        pod_count=5,
        running_pod_count=4,
    )
    assert tenant.pod_count == 5
    assert tenant.running_pod_count == 4


def test_cluster_summary_defaults():
    summary = ClusterSummary()
    assert summary.tenant_count == 0
    assert summary.cluster_cpu_utilization_percent is None


def test_log_entry_fields():
    now = datetime.now(tz=timezone.utc)
    entry = LogEntry(
        timestamp=now,
        pod="my-pod-abc",
        namespace="team-a",
        cluster="c1",
        container="app",
        message="started",
    )
    assert entry.level is None
    assert entry.trace_id is None
