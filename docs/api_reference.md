# API Reference

The platform exposes a REST API documented interactively at `http://localhost:8000/docs` (Swagger UI).

## Base URL

```
http://localhost:8000
```

## Endpoints

### Health

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Liveness check — returns `{"status": "ok"}` |
| GET | `/` | Service info |

---

### Clusters

| Method | Path | Description |
|---|---|---|
| GET | `/clusters` | List registered cluster names |
| GET | `/clusters/{cluster}` | Full cluster snapshot (tenants + nodes + summary) |

**Example — cluster snapshot:**
```bash
curl http://localhost:8000/clusters/ainext-cluster1 | jq .summary
```

---

### Tenants

| Method | Path | Description |
|---|---|---|
| GET | `/clusters/{cluster}/tenants` | List tenant namespace names |
| GET | `/clusters/{cluster}/tenants/{namespace}` | Tenant detail with all pods and storage |

**Example:**
```bash
curl http://localhost:8000/clusters/ainext-cluster1/tenants/tenant-alpha | jq '{pod_count, running_pod_count, storage}'
```

---

### Pods

| Method | Path | Description |
|---|---|---|
| GET | `/clusters/{cluster}/pods` | All pods in the cluster |
| GET | `/clusters/{cluster}/tenants/{namespace}/pods` | Pods in one namespace |
| GET | `/clusters/{cluster}/tenants/{namespace}/pods/{pod}` | Single pod detail |

**Pod response fields:**
```json
{
  "name": "my-app-7d9f-x2kp",
  "namespace": "tenant-alpha",
  "cluster": "ainext-cluster1",
  "node_name": "node-01",
  "phase": "Running",
  "owner_kind": "Deployment",
  "owner_name": "my-app",
  "replica_count": 3,
  "resources": {
    "cpu_request_millicores": 250,
    "cpu_limit_millicores": 500,
    "memory_request_bytes": 268435456,
    "memory_limit_bytes": 536870912
  },
  "utilization": {
    "cpu_utilization_percent": 42.5,
    "memory_utilization_percent": 61.3,
    "cpu_used_millicores": 212.5,
    "memory_used_bytes": 329252045
  }
}
```

---

### Nodes

| Method | Path | Description |
|---|---|---|
| GET | `/clusters/{cluster}/nodes` | All nodes with pods and metrics |
| GET | `/clusters/{cluster}/nodes/{node}` | Single node detail |

---

### Storage

| Method | Path | Description |
|---|---|---|
| GET | `/clusters/{cluster}/storage` | EFS/NFS usage for all tenants |
| GET | `/clusters/{cluster}/storage/{namespace}` | Storage for one tenant |

**Storage response fields:**
```json
{
  "namespace": "tenant-alpha",
  "cluster": "ainext-cluster1",
  "total_capacity_bytes": 107374182400,
  "total_used_bytes": 42949672960,
  "total_utilization_percent": 40.0,
  "pvcs": [
    {
      "name": "data-pvc",
      "storage_class": "efs-sc",
      "storage_type": "EFS",
      "capacity_bytes": 107374182400,
      "used_bytes": 42949672960,
      "utilization_percent": 40.0
    }
  ]
}
```

---

### Logs

| Method | Path | Description |
|---|---|---|
| GET | `/clusters/{cluster}/tenants/{namespace}/pods/{pod}/logs` | Fetch recent log lines |
| GET | `/clusters/{cluster}/tenants/{namespace}/pods/{pod}/logs/stream` | Live SSE stream |

**Query parameters for `/logs`:**

| Parameter | Default | Description |
|---|---|---|
| `container` | (all) | Filter to a specific container name |
| `lines` | 100 | Number of lines to return (max 5000) |

**SSE streaming example:**
```bash
# Terminal
curl -N "http://localhost:8000/clusters/ainext-cluster1/tenants/tenant-alpha/pods/my-pod-xyz/logs/stream"

# JavaScript
const es = new EventSource('/clusters/ainext-cluster1/tenants/tenant-alpha/pods/my-pod-xyz/logs/stream');
es.addEventListener('log', e => console.log(JSON.parse(e.data)));
```

## Response Codes

| Code | Meaning |
|---|---|
| 200 | Success |
| 404 | Cluster, tenant, pod, or node not found |
| 400 | Platform error (upstream unavailable, query failed) |
| 500 | Unhandled server error |
