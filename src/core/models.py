"""Domain models for the observability platform.

Every field maps to a metric or attribute defined in the corresponding spec
file under specs/. Adding a new metric requires updating both the spec and
the relevant model here.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


# ─── Enums ───────────────────────────────────────────────────────────────────

class PodPhase(str, Enum):
    RUNNING = "Running"
    PENDING = "Pending"
    FAILED = "Failed"
    SUCCEEDED = "Succeeded"
    UNKNOWN = "Unknown"


class StorageType(str, Enum):
    EFS = "EFS"
    NFS = "NFS"
    OTHER = "Other"


# ─── Resource sub-models ─────────────────────────────────────────────────────

class ResourceRequirements(BaseModel):
    """CPU/memory requests and limits as declared in the pod spec."""
    cpu_request_millicores: Optional[float] = None
    cpu_limit_millicores: Optional[float] = None
    memory_request_bytes: Optional[float] = None
    memory_limit_bytes: Optional[float] = None


class ResourceUtilization(BaseModel):
    """Actual runtime resource usage collected from Prometheus."""
    cpu_utilization_percent: Optional[float] = None
    memory_utilization_percent: Optional[float] = None
    cpu_used_millicores: Optional[float] = None
    memory_used_bytes: Optional[float] = None


# ─── Container ───────────────────────────────────────────────────────────────

class ContainerInfo(BaseModel):
    name: str
    image: str
    resources: ResourceRequirements = Field(default_factory=ResourceRequirements)
    utilization: Optional[ResourceUtilization] = None
    ready: bool = False
    restart_count: int = 0


# ─── Pod ─────────────────────────────────────────────────────────────────────

class PodInfo(BaseModel):
    name: str
    namespace: str
    cluster: str
    node_name: Optional[str] = None
    phase: PodPhase = PodPhase.UNKNOWN
    containers: List[ContainerInfo] = []
    labels: Dict[str, str] = {}
    # Aggregated across all containers
    resources: ResourceRequirements = Field(default_factory=ResourceRequirements)
    utilization: Optional[ResourceUtilization] = None
    # Owner workload info
    owner_kind: Optional[str] = None    # Deployment | StatefulSet | DaemonSet
    owner_name: Optional[str] = None
    replica_count: Optional[int] = None
    ready_replica_count: Optional[int] = None
    created_at: Optional[datetime] = None
    collected_at: datetime = Field(default_factory=datetime.utcnow)


# ─── Node ────────────────────────────────────────────────────────────────────

class NodeCondition(BaseModel):
    type: str
    status: str
    message: Optional[str] = None
    last_transition: Optional[datetime] = None


class NodeInfo(BaseModel):
    name: str
    cluster: str
    status: str                          # Ready | NotReady | Unknown
    roles: List[str] = []               # control-plane | worker | etc.
    capacity: ResourceRequirements = Field(default_factory=ResourceRequirements)
    allocatable: ResourceRequirements = Field(default_factory=ResourceRequirements)
    utilization: Optional[ResourceUtilization] = None
    pods: List[PodInfo] = []
    pod_count: int = 0
    conditions: List[NodeCondition] = []
    labels: Dict[str, str] = {}
    collected_at: datetime = Field(default_factory=datetime.utcnow)


# ─── Storage ─────────────────────────────────────────────────────────────────

class PVCInfo(BaseModel):
    name: str
    namespace: str
    cluster: str
    storage_class: str
    storage_type: StorageType = StorageType.OTHER
    pv_name: Optional[str] = None
    capacity_bytes: Optional[float] = None
    used_bytes: Optional[float] = None
    available_bytes: Optional[float] = None
    utilization_percent: Optional[float] = None


class TenantStorageInfo(BaseModel):
    namespace: str
    cluster: str
    pvcs: List[PVCInfo] = []
    total_capacity_bytes: float = 0.0
    total_used_bytes: float = 0.0
    total_utilization_percent: Optional[float] = None
    collected_at: datetime = Field(default_factory=datetime.utcnow)


# ─── Tenant ──────────────────────────────────────────────────────────────────

class TenantInfo(BaseModel):
    name: str                            # equals namespace name
    namespace: str
    cluster: str
    pods: List[PodInfo] = []
    pod_count: int = 0
    running_pod_count: int = 0
    # Aggregated resource figures across all pods
    total_resources: ResourceRequirements = Field(default_factory=ResourceRequirements)
    avg_utilization: Optional[ResourceUtilization] = None
    total_utilization: Optional[ResourceUtilization] = None
    storage: Optional[TenantStorageInfo] = None
    collected_at: datetime = Field(default_factory=datetime.utcnow)


# ─── Cluster ─────────────────────────────────────────────────────────────────

class ClusterSummary(BaseModel):
    """High-level cluster metrics without full nested detail."""
    tenant_count: int = 0
    node_count: int = 0
    total_pod_count: int = 0
    total_running_pod_count: int = 0
    cluster_cpu_utilization_percent: Optional[float] = None
    cluster_memory_utilization_percent: Optional[float] = None


class ClusterInfo(BaseModel):
    name: str
    display_name: str = ""
    api_server: str
    labels: Dict[str, str] = {}
    tenants: List[TenantInfo] = []
    nodes: List[NodeInfo] = []
    summary: ClusterSummary = Field(default_factory=ClusterSummary)
    collected_at: datetime = Field(default_factory=datetime.utcnow)


# ─── Log entry ───────────────────────────────────────────────────────────────

class LogEntry(BaseModel):
    timestamp: datetime
    pod: str
    namespace: str
    cluster: str
    container: str
    message: str
    level: Optional[str] = None
    trace_id: Optional[str] = None
    labels: Dict[str, str] = {}
