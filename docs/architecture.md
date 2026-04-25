# Architecture

## Overview

The Observability Platform is a Python-based API service that aggregates monitoring data from multiple Kubernetes clusters into a single unified view. It follows **Spec-Driven Development (SDD)** — every piece of data the platform exposes is defined in a YAML spec before any code is written.

```
┌────────────────────────────────────────────────────────────────┐
│                     Observability Cluster                      │
│                                                                │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │               Observability Platform (this)              │  │
│  │                                                          │  │
│  │  ┌────────────┐  ┌──────────────┐  ┌────────────────┐   │  │
│  │  │ K8s MCP /  │  │ Prometheus   │  │ OpenSearch MCP │   │  │
│  │  │ Direct API │  │ MCP / HTTP   │  │ / Direct API   │   │  │
│  │  └────────────┘  └──────────────┘  └────────────────┘   │  │
│  │         │                │                  │            │  │
│  │  ┌──────┴────────────────┴──────────────────┴──────────┐ │  │
│  │  │                  ClusterService                     │ │  │
│  │  │   (one instance per monitored ainext cluster)       │ │  │
│  │  └─────────────────────────────────────────────────────┘ │  │
│  │                         │                                │  │
│  │  ┌──────────────────────┴──────────────────────────────┐ │  │
│  │  │               FastAPI REST API                      │ │  │
│  │  │  /clusters  /tenants  /pods  /nodes  /storage  /logs│ │  │
│  │  └─────────────────────────────────────────────────────┘ │  │
│  └──────────────────────────────────────────────────────────┘  │
│                                                                │
│  Supporting stack: OpenSearch · Prometheus · OTEL Collector    │
│                    FluentBit · Data Prepper                    │
└────────────────────────────────────────────────────────────────┘
         │                        │
         ▼                        ▼
┌─────────────────┐      ┌─────────────────┐
│ ainext-cluster1 │      │ ainext-cluster2 │
│  namespace: ns1 │      │  namespace: ns1 │
│  namespace: ns2 │      │  namespace: ns2 │
│  nodes: 10      │      │  nodes: 8       │
└─────────────────┘      └─────────────────┘
```

## Key Design Principles

### 1. Spec-Driven Development (SDD)

Every monitoring concern has a YAML spec in `specs/`. The spec defines:
- **What** to collect (metric names, data sources)
- **How** to collect it (PromQL query templates, Kubernetes API paths)
- **Shape** of the data (units, types, relationships)

Implementation follows the spec; the spec does not follow the implementation.

### 2. MCP-First with Direct API Fallback

The platform tries each MCP server first (Kubernetes MCP, Prometheus MCP, OpenSearch MCP). If an MCP server is unavailable, it transparently falls back to the direct API client. This means:
- Full MCP capability when all servers are running
- Degraded-but-functional mode with direct APIs only

### 3. One Service Per Cluster

A `ClusterService` instance is created for each entry in `clusters.yaml`. It holds:
- A `KubernetesInterface` (K8s data)
- A `MetricsInterface` (Prometheus metrics)
- A `LogsInterface` (OpenSearch logs)
- A `StorageInterface` (EFS/NFS metrics)

### 4. Async Throughout

All I/O is async (`asyncio`). Pod metric enrichment for a cluster uses `asyncio.gather()` to fetch all Prometheus metrics concurrently.

## Data Flow

### Pod monitoring

```
API request: GET /clusters/{c}/tenants/{ns}/pods/{pod}
  → ClusterService.get_pod(ns, pod)
  → KubernetesCollector.get_pod()           # spec: kubernetes path
  → PrometheusCollector.get_pod_cpu_*()     # spec: query_template
  → PrometheusCollector.get_pod_memory_*()  # spec: query_template
  → KubernetesCollector.get_replica_count() # spec: owner_kinds
  ← PodInfo (models.py)
```

### Log streaming

```
API request: GET /clusters/{c}/tenants/{ns}/pods/{pod}/logs/stream
  → ClusterService.stream_pod_logs()
  → OpenSearchCollector.stream_pod_logs()   # poll every 2s
  ← SSE events (JSON-encoded LogEntry)
```

## Directory Structure

```
observability/
├── specs/                  # SDD: source of truth for what is collected
├── config/                 # Cluster registry, MCP config, app settings
├── src/
│   ├── core/               # Models, interfaces, exceptions (no I/O)
│   ├── collectors/         # Direct API implementations (K8s, Prom, OS)
│   ├── mcp/                # MCP wrappers around the direct collectors
│   ├── services/           # ClusterService + ServiceRegistry
│   ├── api/                # FastAPI routes and app factory
│   ├── spec_engine/        # Spec loading and validation
│   └── utils/              # Config loading, logging
├── tests/
│   ├── unit/
│   └── integration/
└── docs/
```
