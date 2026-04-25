# Observability Platform

A **spec-driven**, multi-cluster Kubernetes observability platform that monitors pods, nodes, tenants (namespaces), and shared EFS/NFS storage across multiple ainext Kubernetes clusters. Integrates **OpenSearch MCP**, **Prometheus MCP**, and **Kubernetes MCP** with transparent fallback to direct APIs.

## Features

| Domain | What Is Monitored |
|---|---|
| **Pods** | Replica count · CPU/memory requests & limits · Real-time utilization |
| **Nodes** | Capacity · Allocatable resources · CPU/memory utilization · Pod list |
| **Tenants** | Per-namespace aggregation of all pod metrics |
| **Storage** | EFS/NFS PVC usage per tenant (% consumed, bytes used/available) |
| **Logs** | Live log streaming per pod via SSE · Batch log retrieval |

## Architecture at a Glance

```
specs/ → spec engine → collectors (K8s / Prometheus / OpenSearch)
                     ↕ MCP-first with direct API fallback
                     → ClusterService (one per cluster)
                     → FastAPI REST API
```

See [docs/architecture.md](docs/architecture.md) for the full diagram.

## Quick Start

### 1. Install

```bash
pip install -e .
# or for development:
pip install -e ".[dev]"
```

### 2. Configure

```bash
# Environment variables
cp .env.example .env
# Edit .env with your cluster API servers, Prometheus URLs, OpenSearch creds

# Cluster registry
# Edit config/clusters.yaml — add your ainext clusters

# MCP servers (optional — falls back to direct APIs automatically)
# Edit config/mcp_servers.yaml
```

### 3. Run

```bash
python main.py
# API available at http://localhost:8000
# Swagger UI at  http://localhost:8000/docs
```

## Configuration

All configuration is **YAML-based with no hardcoded values**. Environment variable substitution (`${VAR}`) is supported in all YAML files.

| File | Purpose |
|---|---|
| `config/config.yaml` | App settings, collection intervals, API behaviour |
| `config/clusters.yaml` | List of monitored ainext clusters |
| `config/mcp_servers.yaml` | MCP server endpoints and fallback settings |
| `.env` | Secrets and cluster URLs (never committed) |

## Spec-Driven Development

Every metric the platform exposes is defined in `specs/` **before** any code is written. The spec is the contract; the implementation satisfies it.

```yaml
# specs/pod_spec.yaml (excerpt)
- name: cpu_utilization_percent
  type: gauge
  source: prometheus
  query_template: >
    round(
      sum by (pod, namespace) (
        rate(container_cpu_usage_seconds_total{namespace="{namespace}", pod="{pod}"}[5m])
      ) * 1000 / ... * 100
    , 0.01)
```

See [docs/sdd_guide.md](docs/sdd_guide.md) to learn how to add new metrics.

## API

| Endpoint | Description |
|---|---|
| `GET /clusters` | List registered clusters |
| `GET /clusters/{c}` | Full cluster snapshot |
| `GET /clusters/{c}/tenants` | List tenant namespaces |
| `GET /clusters/{c}/tenants/{ns}` | Tenant with pods and storage |
| `GET /clusters/{c}/tenants/{ns}/pods/{pod}` | Single pod with live metrics |
| `GET /clusters/{c}/nodes` | All nodes with metrics |
| `GET /clusters/{c}/storage` | EFS/NFS usage for all tenants |
| `GET /clusters/{c}/tenants/{ns}/pods/{pod}/logs` | Recent logs |
| `GET /clusters/{c}/tenants/{ns}/pods/{pod}/logs/stream` | **Live SSE log stream** |

Full API reference: [docs/api_reference.md](docs/api_reference.md)

## MCP Integration

The platform connects to three MCP servers and falls back to direct APIs automatically:

```
K8s MCP  (stdio)  → kubectl-mcp-server  → Kubernetes API
Prom MCP (SSE)    → prometheus-mcp      → Prometheus HTTP
OS MCP   (stdio)  → opensearch-mcp      → OpenSearch REST
```

See [docs/mcp_integration.md](docs/mcp_integration.md).

## Testing

```bash
# Unit tests (no cluster needed)
pytest tests/unit/ -v

# Validate specs
make validate-specs

# Lint
make lint
```

## Project Structure

```
observability/
├── specs/                      # SDD: what to collect (source of truth)
│   ├── pod_spec.yaml
│   ├── node_spec.yaml
│   ├── tenant_spec.yaml
│   ├── cluster_spec.yaml
│   └── storage_spec.yaml
├── config/                     # All configuration (no hardcoding)
│   ├── config.yaml
│   ├── clusters.yaml
│   └── mcp_servers.yaml
├── src/
│   ├── core/                   # Models, interfaces, exceptions (pure)
│   ├── collectors/             # Direct API implementations
│   ├── mcp/                    # MCP wrappers with fallback
│   ├── services/               # ClusterService + ServiceRegistry
│   ├── api/                    # FastAPI routes
│   ├── spec_engine/            # Spec loading and validation
│   └── utils/                  # Config loading, logging
├── tests/
│   ├── unit/
│   └── integration/
├── docs/
│   ├── architecture.md
│   ├── sdd_guide.md
│   ├── api_reference.md
│   └── mcp_integration.md
├── main.py
├── pyproject.toml
└── .env.example
```
