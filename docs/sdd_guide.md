# Spec-Driven Development (SDD) Guide

## What Is SDD?

Spec-Driven Development means the YAML spec files in `specs/` are the **authoritative contract** for what the platform does. Code is written to satisfy the spec, not the other way around.

## Spec Structure

Every spec file follows this schema:

```yaml
version: "1.0"           # semver; breaking changes bump major
kind: <SpecType>         # e.g. PodMonitoringSpec
description: >           # human-readable summary
  What this spec covers.

# ... spec body ...
```

## The Five Specs

| File | Kind | Covers |
|---|---|---|
| `pod_spec.yaml` | PodMonitoringSpec | Per-pod CPU/memory limits, utilization, logs |
| `node_spec.yaml` | NodeMonitoringSpec | Node capacity, utilization, health conditions |
| `tenant_spec.yaml` | TenantMonitoringSpec | Namespace-level aggregations, storage |
| `cluster_spec.yaml` | ClusterMonitoringSpec | Cluster summary, tenant/node discovery |
| `storage_spec.yaml` | StorageMonitoringSpec | EFS/NFS PVC metrics, per-tenant breakdown |

## Adding a New Metric

Follow these steps when adding any new metric:

### Step 1 — Update the spec

```yaml
# specs/pod_spec.yaml — add to the `utilization` section:
  - name: network_receive_bytes_per_second
    type: gauge
    unit: bytes/s
    description: "Network bytes received per second"
    source: prometheus
    query_template: >
      sum by (pod, namespace) (
        rate(container_network_receive_bytes_total{
          namespace="{namespace}", pod="{pod}"
        }[5m])
      )
```

### Step 2 — Update the model

```python
# src/core/models.py — add field to ResourceUtilization:
class ResourceUtilization(BaseModel):
    ...
    network_receive_bytes_per_second: Optional[float] = None
```

### Step 3 — Update the collector

```python
# src/collectors/prometheus_collector.py — add method:
async def get_pod_network_receive(self, cluster, namespace, pod) -> Optional[float]:
    q = f'sum by (pod, namespace) (rate(container_network_receive_bytes_total{{namespace="{namespace}", pod="{pod}"}}[5m]))'
    return _first_value(await self.instant_query(cluster, q))
```

### Step 4 — Update the interface

```python
# src/core/interfaces.py — add to MetricsInterface:
@abstractmethod
async def get_pod_network_receive(self, cluster, namespace, pod) -> Optional[float]: ...
```

### Step 5 — Wire it in the service

```python
# src/services/cluster_service.py — in _enrich_pod_metrics():
net_rx = await self._metrics.get_pod_network_receive(self.name, ns, name)
pod.utilization.network_receive_bytes_per_second = net_rx
```

### Step 6 — Run the validator

```bash
python -c "
from src.spec_engine.loader import SpecRegistry
from src.spec_engine.validator import validate_all
r = SpecRegistry('specs/')
r.load_all()
validate_all(r._specs)
print('All specs valid')
"
```

## Spec Versioning

- **Patch** (1.0 → 1.0.1): Add optional fields, fix description typos
- **Minor** (1.0 → 1.1): Add new optional metrics or sections
- **Major** (1.0 → 2.0): Remove or rename fields (breaking for consumers)

Bump the `version` field in the spec when you change it.

## Spec Validation at Startup

When `validate_on_startup: true` in `config.yaml` (the default), the platform validates all spec files before accepting requests. A malformed spec or missing placeholder token in a `query_template` will abort startup with a clear error message.

To run validation manually:

```bash
python -m pytest tests/unit/test_spec_loader.py -v
```
