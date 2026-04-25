# MCP Integration Guide

## What Is MCP?

The [Model Context Protocol](https://modelcontextprotocol.io) (MCP) is a standard protocol for connecting AI models to external tools and data sources. This platform acts as an **MCP client**, connecting to three MCP servers:

| Server | What It Provides |
|---|---|
| Kubernetes MCP | `list_pods`, `list_nodes`, `list_namespaces`, `get_pod`, etc. |
| Prometheus MCP | `instant_query`, `range_query` |
| OpenSearch MCP | `search`, `scroll`, `get_index` |

## Architecture

```
Observability Platform (MCP client)
        │
        ├── kubectl-mcp-server  (stdio)  → Kubernetes API
        ├── prometheus-mcp      (SSE)    → Prometheus HTTP API
        └── opensearch-mcp      (stdio)  → OpenSearch REST API
```

## Transport Types

### stdio (default for kubectl-mcp-server, opensearch-mcp)

The platform spawns the MCP server as a subprocess and communicates over stdin/stdout.

```yaml
# config/mcp_servers.yaml
kubernetes:
  transport: "stdio"
  command: "kubectl-mcp-server"
  args: []
```

### SSE (Server-Sent Events)

For MCP servers that expose an HTTP endpoint.

```yaml
prometheus:
  transport: "sse"
  url: "http://prometheus-mcp-server:8080/sse"
```

## Fallback Behaviour

Every MCP wrapper (`src/mcp/*.py`) catches all exceptions from the MCP session and falls back to the direct API collector silently:

```python
async def list_pods(self, cluster, namespace=None):
    if self._session:
        try:
            raw = await self._session.call_tool("list_pods", {...})
            ...
        except Exception as exc:
            log.debug("k8s_mcp.fallback", error=str(exc))
    return await self._direct.list_pods(cluster, namespace)   # fallback
```

Set `fallback_to_direct_api: false` in `mcp_servers.yaml` to make a missing MCP server a hard failure.

## Running MCP Servers

### Kubernetes MCP

```bash
# Install
pip install kubectl-mcp-server   # or your preferred K8s MCP server

# The platform spawns it automatically via stdio transport
```

### Prometheus MCP

```bash
# Example SSE-based server
docker run -p 8080:8080 \
  -e PROMETHEUS_URL=http://prometheus:9090 \
  ghcr.io/example/prometheus-mcp-server:latest
```

### OpenSearch MCP

```bash
# stdio-based; started automatically by the platform
pip install opensearch-mcp-server
```

## Disabling MCP

To use only direct APIs (useful in development):

```yaml
# config/mcp_servers.yaml
mcp_servers:
  kubernetes:
    enabled: false
  prometheus:
    enabled: false
  opensearch:
    enabled: false
```

Or globally:

```yaml
# config/config.yaml
mcp:
  enabled: false
```

## Debugging MCP

Enable `DEBUG` log level in `config/config.yaml`:

```yaml
app:
  log_level: "DEBUG"
```

MCP fallback events are logged at `DEBUG` level as `k8s_mcp.fallback`, `prom_mcp.fallback`, and `os_mcp.fallback`.
