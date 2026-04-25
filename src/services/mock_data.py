"""Static mock data used when mock_mode is enabled.

All values are realistic but entirely fabricated.  Designed to look like a
real two-cluster ainext deployment with three tenants per cluster.
"""
from __future__ import annotations

from datetime import datetime, timezone

from src.core.models import (
    ClusterInfo,
    ClusterSummary,
    ContainerInfo,
    LogEntry,
    NodeCondition,
    NodeInfo,
    PVCInfo,
    PodInfo,
    PodPhase,
    ResourceRequirements,
    ResourceUtilization,
    StorageType,
    TenantInfo,
    TenantStorageInfo,
)

_NOW = datetime(2026, 4, 25, 10, 0, 0, tzinfo=timezone.utc)

# ─── Helpers ─────────────────────────────────────────────────────────────────

def _req(cpu_req, cpu_lim, mem_req_mb, mem_lim_mb) -> ResourceRequirements:
    return ResourceRequirements(
        cpu_request_millicores=cpu_req,
        cpu_limit_millicores=cpu_lim,
        memory_request_bytes=mem_req_mb * 1024 ** 2,
        memory_limit_bytes=mem_lim_mb * 1024 ** 2,
    )


def _util(cpu_pct, mem_pct, cpu_mc, mem_mb) -> ResourceUtilization:
    return ResourceUtilization(
        cpu_utilization_percent=cpu_pct,
        memory_utilization_percent=mem_pct,
        cpu_used_millicores=cpu_mc,
        memory_used_bytes=mem_mb * 1024 ** 2,
    )


def _container(name: str, image: str, cpu_req, cpu_lim, mem_req_mb, mem_lim_mb,
               cpu_pct, mem_pct) -> ContainerInfo:
    cpu_mc = cpu_lim * cpu_pct / 100
    mem_mb_used = mem_lim_mb * mem_pct / 100
    return ContainerInfo(
        name=name,
        image=image,
        resources=_req(cpu_req, cpu_lim, mem_req_mb, mem_lim_mb),
        utilization=_util(cpu_pct, mem_pct, cpu_mc, mem_mb_used),
        ready=True,
        restart_count=0,
    )


def _pod(name, ns, cluster, node, owner_kind, owner_name, replicas,
         cpu_req, cpu_lim, mem_req_mb, mem_lim_mb,
         cpu_pct, mem_pct, containers) -> PodInfo:
    cpu_mc = cpu_lim * cpu_pct / 100
    mem_mb_used = mem_lim_mb * mem_pct / 100
    return PodInfo(
        name=name,
        namespace=ns,
        cluster=cluster,
        node_name=node,
        phase=PodPhase.RUNNING,
        containers=containers,
        labels={"app": owner_name, "tenant": ns},
        resources=_req(cpu_req, cpu_lim, mem_req_mb, mem_lim_mb),
        utilization=_util(cpu_pct, mem_pct, cpu_mc, mem_mb_used),
        owner_kind=owner_kind,
        owner_name=owner_name,
        replica_count=replicas,
        ready_replica_count=replicas,
        created_at=_NOW,
    )


def _pvc(name, ns, cluster, sc, stype, cap_gb, used_gb) -> PVCInfo:
    cap = cap_gb * 1024 ** 3
    used = used_gb * 1024 ** 3
    return PVCInfo(
        name=name,
        namespace=ns,
        cluster=cluster,
        storage_class=sc,
        storage_type=stype,
        pv_name=f"pv-{name}",
        capacity_bytes=cap,
        used_bytes=used,
        available_bytes=cap - used,
        utilization_percent=round(used / cap * 100, 1),
    )


# ─────────────────────────────────────────────────────────────────────────────
#  CLUSTER 1  —  ainext-cluster1  (us-east-1)
# ─────────────────────────────────────────────────────────────────────────────

# ── Pods ─────────────────────────────────────────────────────────────────────

C1_ALPHA_PODS = [
    _pod("frontend-6d8f9-x2kp", "tenant-alpha", "ainext-cluster1", "node-01",
         "Deployment", "frontend", 3, 250, 500, 256, 512, 38.4, 51.2,
         [_container("app", "nginx:1.25", 250, 500, 256, 512, 38.4, 51.2)]),
    _pod("frontend-6d8f9-w8mn", "tenant-alpha", "ainext-cluster1", "node-02",
         "Deployment", "frontend", 3, 250, 500, 256, 512, 41.0, 48.6,
         [_container("app", "nginx:1.25", 250, 500, 256, 512, 41.0, 48.6)]),
    _pod("frontend-6d8f9-r5qt", "tenant-alpha", "ainext-cluster1", "node-01",
         "Deployment", "frontend", 3, 250, 500, 256, 512, 36.2, 52.8,
         [_container("app", "nginx:1.25", 250, 500, 256, 512, 36.2, 52.8)]),
    _pod("backend-api-5c8b9-jvp4", "tenant-alpha", "ainext-cluster1", "node-02",
         "Deployment", "backend-api", 2, 500, 1000, 512, 1024, 62.5, 71.3,
         [_container("api", "myapp/backend:2.1.0", 500, 1000, 512, 1024, 62.5, 71.3),
          _container("sidecar", "envoyproxy/envoy:v1.28", 50, 100, 64, 128, 12.0, 23.4)]),
    _pod("backend-api-5c8b9-q7ks", "tenant-alpha", "ainext-cluster1", "node-03",
         "Deployment", "backend-api", 2, 500, 1000, 512, 1024, 58.9, 68.4,
         [_container("api", "myapp/backend:2.1.0", 500, 1000, 512, 1024, 58.9, 68.4),
          _container("sidecar", "envoyproxy/envoy:v1.28", 50, 100, 64, 128, 10.5, 21.1)]),
    _pod("redis-cache-0", "tenant-alpha", "ainext-cluster1", "node-01",
         "StatefulSet", "redis-cache", 1, 200, 400, 256, 512, 15.3, 44.8,
         [_container("redis", "redis:7.2-alpine", 200, 400, 256, 512, 15.3, 44.8)]),
]

C1_BETA_PODS = [
    _pod("ml-trainer-7f4d2-mnk8", "tenant-beta", "ainext-cluster1", "node-02",
         "Deployment", "ml-trainer", 2, 1000, 2000, 1024, 4096, 78.4, 82.1,
         [_container("trainer", "myapp/ml-trainer:1.3", 1000, 2000, 1024, 4096, 78.4, 82.1)]),
    _pod("ml-trainer-7f4d2-xp2r", "tenant-beta", "ainext-cluster1", "node-03",
         "Deployment", "ml-trainer", 2, 1000, 2000, 1024, 4096, 81.2, 79.6,
         [_container("trainer", "myapp/ml-trainer:1.3", 1000, 2000, 1024, 4096, 81.2, 79.6)]),
    _pod("data-processor-0", "tenant-beta", "ainext-cluster1", "node-01",
         "StatefulSet", "data-processor", 1, 500, 1000, 512, 2048, 45.0, 60.2,
         [_container("processor", "myapp/data-proc:0.9", 500, 1000, 512, 2048, 45.0, 60.2)]),
    _pod("notebook-server-6bc5-l4zt", "tenant-beta", "ainext-cluster1", "node-02",
         "Deployment", "notebook-server", 1, 500, 2000, 1024, 8192, 22.3, 35.8,
         [_container("jupyter", "jupyter/scipy-notebook:2024-01", 500, 2000, 1024, 8192, 22.3, 35.8)]),
]

C1_GAMMA_PODS = [
    _pod("gateway-9f1e3-bq6n", "tenant-gamma", "ainext-cluster1", "node-01",
         "Deployment", "api-gateway", 2, 300, 600, 256, 512, 31.0, 40.5,
         [_container("gateway", "myapp/gateway:3.0", 300, 600, 256, 512, 31.0, 40.5)]),
    _pod("gateway-9f1e3-yx7m", "tenant-gamma", "ainext-cluster1", "node-03",
         "Deployment", "api-gateway", 2, 300, 600, 256, 512, 28.7, 38.2,
         [_container("gateway", "myapp/gateway:3.0", 300, 600, 256, 512, 28.7, 38.2)]),
    _pod("worker-cron-4a2b1-qp9v", "tenant-gamma", "ainext-cluster1", "node-02",
         "Deployment", "worker-cron", 3, 100, 200, 128, 256, 8.4, 22.1,
         [_container("worker", "myapp/worker:1.0", 100, 200, 128, 256, 8.4, 22.1)]),
    _pod("worker-cron-4a2b1-rt3k", "tenant-gamma", "ainext-cluster1", "node-01",
         "Deployment", "worker-cron", 3, 100, 200, 128, 256, 7.9, 20.8,
         [_container("worker", "myapp/worker:1.0", 100, 200, 128, 256, 7.9, 20.8)]),
    _pod("worker-cron-4a2b1-hx6j", "tenant-gamma", "ainext-cluster1", "node-03",
         "Deployment", "worker-cron", 3, 100, 200, 128, 256, 9.1, 23.5,
         [_container("worker", "myapp/worker:1.0", 100, 200, 128, 256, 9.1, 23.5)]),
]

# ── Nodes ────────────────────────────────────────────────────────────────────

_READY_CONDITIONS = [
    NodeCondition(type="Ready", status="True"),
    NodeCondition(type="MemoryPressure", status="False"),
    NodeCondition(type="DiskPressure", status="False"),
    NodeCondition(type="PIDPressure", status="False"),
    NodeCondition(type="NetworkUnavailable", status="False"),
]

C1_NODES = [
    NodeInfo(
        name="node-01", cluster="ainext-cluster1", status="Ready",
        roles=["worker"],
        capacity=_req(8000, 8000, 32768, 32768),
        allocatable=_req(7800, 7800, 30720, 30720),
        utilization=_util(52.3, 61.4, 4184, 18874),
        pod_count=6, conditions=_READY_CONDITIONS,
        labels={"node-role.kubernetes.io/worker": "true", "zone": "us-east-1a"},
    ),
    NodeInfo(
        name="node-02", cluster="ainext-cluster1", status="Ready",
        roles=["worker"],
        capacity=_req(8000, 8000, 32768, 32768),
        allocatable=_req(7800, 7800, 30720, 30720),
        utilization=_util(68.7, 74.2, 5496, 22810),
        pod_count=5, conditions=_READY_CONDITIONS,
        labels={"node-role.kubernetes.io/worker": "true", "zone": "us-east-1b"},
    ),
    NodeInfo(
        name="node-03", cluster="ainext-cluster1", status="Ready",
        roles=["control-plane"],
        capacity=_req(4000, 4000, 16384, 16384),
        allocatable=_req(3800, 3800, 14336, 14336),
        utilization=_util(34.1, 45.8, 1364, 6563),
        pod_count=4, conditions=_READY_CONDITIONS,
        labels={"node-role.kubernetes.io/control-plane": "true", "zone": "us-east-1c"},
    ),
]

# ── Storage ──────────────────────────────────────────────────────────────────

def _storage(ns: str, pvcs) -> TenantStorageInfo:
    total_cap = sum(p.capacity_bytes or 0 for p in pvcs)
    total_used = sum(p.used_bytes or 0 for p in pvcs)
    return TenantStorageInfo(
        namespace=ns, cluster="ainext-cluster1", pvcs=pvcs,
        total_capacity_bytes=total_cap, total_used_bytes=total_used,
        total_utilization_percent=round(total_used / total_cap * 100, 1),
    )


C1_STORAGE = {
    "tenant-alpha": _storage("tenant-alpha", [
        _pvc("alpha-data-pvc",  "tenant-alpha", "ainext-cluster1", "efs-sc",  StorageType.EFS, 100, 42),
        _pvc("alpha-cache-pvc", "tenant-alpha", "ainext-cluster1", "nfs-sc",  StorageType.NFS, 50,  15),
    ]),
    "tenant-beta": _storage("tenant-beta", [
        _pvc("beta-model-pvc",  "tenant-beta", "ainext-cluster1", "efs-sc", StorageType.EFS, 500, 318),
        _pvc("beta-data-pvc",   "tenant-beta", "ainext-cluster1", "efs-sc", StorageType.EFS, 200, 174),
    ]),
    "tenant-gamma": _storage("tenant-gamma", [
        _pvc("gamma-logs-pvc",  "tenant-gamma", "ainext-cluster1", "nfs-sc", StorageType.NFS, 200, 87),
        _pvc("gamma-db-pvc",    "tenant-gamma", "ainext-cluster1", "efs-sc", StorageType.EFS, 100, 61),
    ]),
}

# ─────────────────────────────────────────────────────────────────────────────
#  CLUSTER 2  —  ainext-cluster2  (us-west-2)
# ─────────────────────────────────────────────────────────────────────────────

C2_DELTA_PODS = [
    _pod("auth-service-8b3c1-zp4n", "tenant-delta", "ainext-cluster2", "node-w1",
         "Deployment", "auth-service", 2, 200, 400, 256, 512, 24.8, 38.6,
         [_container("auth", "myapp/auth:4.2", 200, 400, 256, 512, 24.8, 38.6)]),
    _pod("auth-service-8b3c1-kq7r", "tenant-delta", "ainext-cluster2", "node-w2",
         "Deployment", "auth-service", 2, 200, 400, 256, 512, 26.1, 41.2,
         [_container("auth", "myapp/auth:4.2", 200, 400, 256, 512, 26.1, 41.2)]),
    _pod("postgres-0", "tenant-delta", "ainext-cluster2", "node-w1",
         "StatefulSet", "postgres", 1, 500, 1000, 512, 2048, 18.4, 52.3,
         [_container("postgres", "postgres:16-alpine", 500, 1000, 512, 2048, 18.4, 52.3)]),
]

C2_EPSILON_PODS = [
    _pod("reporting-7d5a2-mn3p", "tenant-epsilon", "ainext-cluster2", "node-w2",
         "Deployment", "reporting", 1, 300, 600, 256, 1024, 44.2, 63.5,
         [_container("report", "myapp/reporting:1.8", 300, 600, 256, 1024, 44.2, 63.5)]),
    _pod("scheduler-0", "tenant-epsilon", "ainext-cluster2", "node-cp",
         "StatefulSet", "scheduler", 1, 100, 200, 128, 256, 5.2, 18.3,
         [_container("scheduler", "myapp/scheduler:2.0", 100, 200, 128, 256, 5.2, 18.3)]),
]

C2_NODES = [
    NodeInfo(
        name="node-w1", cluster="ainext-cluster2", status="Ready",
        roles=["worker"],
        capacity=_req(8000, 8000, 32768, 32768),
        allocatable=_req(7800, 7800, 30720, 30720),
        utilization=_util(41.2, 55.7, 3296, 17116),
        pod_count=3, conditions=_READY_CONDITIONS,
        labels={"node-role.kubernetes.io/worker": "true", "zone": "us-west-2a"},
    ),
    NodeInfo(
        name="node-w2", cluster="ainext-cluster2", status="Ready",
        roles=["worker"],
        capacity=_req(8000, 8000, 32768, 32768),
        allocatable=_req(7800, 7800, 30720, 30720),
        utilization=_util(38.6, 49.3, 3088, 15155),
        pod_count=3, conditions=_READY_CONDITIONS,
        labels={"node-role.kubernetes.io/worker": "true", "zone": "us-west-2b"},
    ),
    NodeInfo(
        name="node-cp", cluster="ainext-cluster2", status="Ready",
        roles=["control-plane"],
        capacity=_req(4000, 4000, 16384, 16384),
        allocatable=_req(3800, 3800, 14336, 14336),
        utilization=_util(22.8, 31.4, 912, 4502),
        pod_count=2, conditions=_READY_CONDITIONS,
        labels={"node-role.kubernetes.io/control-plane": "true", "zone": "us-west-2c"},
    ),
]

C2_STORAGE = {
    "tenant-delta": _storage("tenant-delta", [
        _pvc("delta-db-pvc",   "tenant-delta", "ainext-cluster2", "efs-sc", StorageType.EFS, 200, 98),
        _pvc("delta-logs-pvc", "tenant-delta", "ainext-cluster2", "nfs-sc", StorageType.NFS, 100, 31),
    ]),
    "tenant-epsilon": _storage("tenant-epsilon", [
        _pvc("eps-reports-pvc", "tenant-epsilon", "ainext-cluster2", "efs-sc", StorageType.EFS, 500, 412),
    ]),
}

# ─────────────────────────────────────────────────────────────────────────────
#  Combined registry
# ─────────────────────────────────────────────────────────────────────────────

CLUSTER_PODS: dict = {
    "ainext-cluster1": {
        "tenant-alpha": C1_ALPHA_PODS,
        "tenant-beta":  C1_BETA_PODS,
        "tenant-gamma": C1_GAMMA_PODS,
    },
    "ainext-cluster2": {
        "tenant-delta":   C2_DELTA_PODS,
        "tenant-epsilon": C2_EPSILON_PODS,
    },
}

CLUSTER_NODES: dict = {
    "ainext-cluster1": C1_NODES,
    "ainext-cluster2": C2_NODES,
}

CLUSTER_STORAGE: dict = {
    "ainext-cluster1": C1_STORAGE,
    "ainext-cluster2": C2_STORAGE,
}

# ─── Log messages pool ────────────────────────────────────────────────────────

LOG_MESSAGES = [
    ("INFO",  "Server started successfully on port 8080"),
    ("INFO",  "Health check passed"),
    ("INFO",  'GET /api/v1/health 200 OK  2ms'),
    ("INFO",  'POST /api/v1/data 201 Created  45ms'),
    ("INFO",  'GET /api/v1/metrics 200 OK  8ms'),
    ("DEBUG", "Cache hit for key user:session:abc123"),
    ("DEBUG", "Database connection pool: 5/20 connections active"),
    ("INFO",  "Processed 142 events in batch"),
    ("WARN",  "Response time 850ms exceeded threshold 500ms"),
    ("INFO",  'GET /api/v1/users/42 200 OK  12ms'),
    ("ERROR", "Retry attempt 1/3 for upstream service"),
    ("INFO",  "Retry succeeded on attempt 2"),
    ("INFO",  "Scheduled job reconcile-cache completed in 1.2s"),
    ("DEBUG", "Trace id=7f3a9b2c span=api.handler"),
    ("INFO",  "Feature flag dark-launch-v2 evaluated: false"),
    ("INFO",  'DELETE /api/v1/sessions/xyz 204 No Content  5ms'),
    ("WARN",  "Memory usage at 71% — approaching limit"),
    ("INFO",  "Config reloaded from /etc/config/app.yaml"),
]
