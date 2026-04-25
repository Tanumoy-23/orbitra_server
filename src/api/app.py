"""FastAPI application factory.

Startup logic:
  mock_mode: true  → uses MockServiceRegistry (no real K8s/Prometheus/OpenSearch needed)
  mock_mode: false → connects MCP servers, builds real ServiceRegistry
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response

from src.api.routes import clusters, logs, nodes, pods, storage, tenants
from src.core.exceptions import ObservabilityError
from src.utils.config_loader import Config, ClustersConfig, MCPConfig
from src.utils.logger import get_logger

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    cfg: Config = app.state.config

    if cfg.mock_mode:
        # ── Mock mode: no real connections needed ─────────────────────────────
        from src.services.mock_service import MockServiceRegistry
        app.state.registry = MockServiceRegistry()
        log.info("app.mock_mode", clusters=app.state.registry.list_clusters())
    else:
        # ── Production mode ───────────────────────────────────────────────────
        from src.mcp.client import MCPClientManager
        from src.services.registry import ServiceRegistry
        from src.spec_engine.loader import SpecRegistry
        from src.spec_engine.validator import validate_all

        clusters_cfg: ClustersConfig = app.state.clusters_cfg
        mcp_cfg: MCPConfig = app.state.mcp_cfg

        spec_registry = SpecRegistry(cfg.specs_directory)
        spec_registry.load_all()
        if cfg.validate_specs_on_startup:
            validate_all(spec_registry._specs)
        app.state.spec_registry = spec_registry

        mcp_manager = MCPClientManager()
        if mcp_cfg.kubernetes.enabled:
            await mcp_manager.connect_server("kubernetes", mcp_cfg.kubernetes)
        if mcp_cfg.prometheus.enabled:
            await mcp_manager.connect_server("prometheus", mcp_cfg.prometheus)
        if mcp_cfg.opensearch.enabled:
            await mcp_manager.connect_server("opensearch", mcp_cfg.opensearch)
        app.state.mcp_manager = mcp_manager

        registry = ServiceRegistry()
        await registry.build(
            clusters_cfg, mcp_cfg, mcp_manager,
            timeout=cfg.collection.timeout_seconds,
        )
        app.state.registry = registry
        log.info("app.started", clusters=registry.list_clusters())

    yield
    log.info("app.shutting_down")


def _home_page(config: Config, clusters: list) -> str:
    mode_badge = (
        '<span class="badge mock">⚡ Mock Mode</span>'
        if config.mock_mode else
        '<span class="badge live">🟢 Live Mode</span>'
    )
    cluster_rows = "".join(
        f"""
        <tr>
          <td><span class="dot green"></span>{c}</td>
          <td><a href="/clusters/{c}/tenants" target="_blank">/clusters/{c}/tenants</a></td>
          <td><a href="/clusters/{c}/nodes" target="_blank">/clusters/{c}/nodes</a></td>
          <td><a href="/clusters/{c}/storage" target="_blank">/clusters/{c}/storage</a></td>
        </tr>"""
        for c in clusters
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
  <title>Observability Platform</title>
  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: #0f1117;
      color: #e2e8f0;
      min-height: 100vh;
      padding: 40px 24px;
    }}
    .container {{ max-width: 900px; margin: 0 auto; }}

    /* ── Header ── */
    .header {{ display: flex; align-items: center; gap: 16px; margin-bottom: 40px; }}
    .logo {{
      width: 48px; height: 48px; border-radius: 12px;
      background: linear-gradient(135deg, #6366f1, #8b5cf6);
      display: flex; align-items: center; justify-content: center;
      font-size: 24px;
    }}
    h1 {{ font-size: 26px; font-weight: 700; color: #f1f5f9; }}
    h1 span {{ color: #818cf8; }}
    .subtitle {{ color: #94a3b8; font-size: 14px; margin-top: 2px; }}

    /* ── Status bar ── */
    .status-bar {{
      display: flex; align-items: center; gap: 12px;
      background: #1e2130; border: 1px solid #2d3148;
      border-radius: 12px; padding: 16px 20px; margin-bottom: 32px;
    }}
    .status-dot {{
      width: 10px; height: 10px; border-radius: 50%;
      background: #22c55e;
      box-shadow: 0 0 8px #22c55e;
      animation: pulse 2s infinite;
    }}
    @keyframes pulse {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.4; }}
    }}
    .status-text {{ font-weight: 600; font-size: 15px; color: #f1f5f9; }}
    .status-meta {{ color: #64748b; font-size: 13px; margin-left: auto; }}
    .badge {{
      padding: 3px 10px; border-radius: 20px; font-size: 12px; font-weight: 600;
    }}
    .badge.mock {{ background: #1e3a5f; color: #60a5fa; border: 1px solid #3b82f6; }}
    .badge.live  {{ background: #14532d; color: #4ade80; border: 1px solid #22c55e; }}

    /* ── Info cards ── */
    .cards {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-bottom: 32px; }}
    .card {{
      background: #1e2130; border: 1px solid #2d3148;
      border-radius: 12px; padding: 20px;
    }}
    .card-label {{ font-size: 12px; color: #64748b; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 6px; }}
    .card-value {{ font-size: 28px; font-weight: 700; color: #f1f5f9; }}
    .card-sub   {{ font-size: 12px; color: #94a3b8; margin-top: 4px; }}

    /* ── Section headers ── */
    h2 {{ font-size: 15px; font-weight: 600; color: #94a3b8;
          text-transform: uppercase; letter-spacing: 0.06em;
          margin-bottom: 12px; }}

    /* ── Cluster table ── */
    .table-wrap {{
      background: #1e2130; border: 1px solid #2d3148;
      border-radius: 12px; overflow: hidden; margin-bottom: 32px;
    }}
    table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
    th {{
      background: #161824; color: #64748b;
      font-size: 12px; font-weight: 600; text-transform: uppercase;
      letter-spacing: 0.05em; padding: 12px 16px; text-align: left;
    }}
    td {{ padding: 13px 16px; border-top: 1px solid #2d3148; color: #cbd5e1; }}
    tr:hover td {{ background: #252840; }}
    td a {{ color: #818cf8; text-decoration: none; font-family: monospace; font-size: 12px; }}
    td a:hover {{ text-decoration: underline; }}
    .dot {{
      display: inline-block; width: 8px; height: 8px;
      border-radius: 50%; margin-right: 8px;
    }}
    .dot.green {{ background: #22c55e; box-shadow: 0 0 6px #22c55e; }}

    /* ── Quick links ── */
    .links {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; margin-bottom: 32px; }}
    .link-card {{
      background: #1e2130; border: 1px solid #2d3148; border-radius: 12px;
      padding: 16px 20px; display: flex; align-items: center; gap: 14px;
      text-decoration: none; color: inherit;
      transition: border-color 0.15s, background 0.15s;
    }}
    .link-card:hover {{ border-color: #6366f1; background: #23264a; }}
    .link-icon {{ font-size: 22px; }}
    .link-title {{ font-weight: 600; font-size: 14px; color: #f1f5f9; }}
    .link-desc  {{ font-size: 12px; color: #64748b; margin-top: 2px; }}
    .link-arrow {{ margin-left: auto; color: #4b5563; font-size: 18px; }}

    /* ── Footer ── */
    .footer {{ text-align: center; color: #374151; font-size: 12px; margin-top: 8px; }}
  </style>
</head>
<body>
  <div class="container">

    <!-- Header -->
    <div class="header">
      <div class="logo">📡</div>
      <div>
        <h1>Observability <span>Platform</span></h1>
        <div class="subtitle">Multi-cluster Kubernetes monitoring &nbsp;·&nbsp; v{config.app.version}</div>
      </div>
    </div>

    <!-- Status bar -->
    <div class="status-bar">
      <div class="status-dot"></div>
      <div class="status-text">Backend server is up and running</div>
      {mode_badge}
      <div class="status-meta">Port {config.app.port}</div>
    </div>

    <!-- Info cards -->
    <div class="cards">
      <div class="card">
        <div class="card-label">Clusters</div>
        <div class="card-value">{len(clusters)}</div>
        <div class="card-sub">ainext clusters monitored</div>
      </div>
      <div class="card">
        <div class="card-label">Mode</div>
        <div class="card-value" style="font-size:18px;padding-top:5px">{"Mock" if config.mock_mode else "Live"}</div>
        <div class="card-sub">{"Sample data · no real cluster needed" if config.mock_mode else "Connected to real clusters"}</div>
      </div>
      <div class="card">
        <div class="card-label">Version</div>
        <div class="card-value" style="font-size:22px;padding-top:4px">{config.app.version}</div>
        <div class="card-sub">Spec-driven development (SDD)</div>
      </div>
    </div>

    <!-- Cluster table -->
    <h2>Registered Clusters</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Cluster</th>
            <th>Tenants</th>
            <th>Nodes</th>
            <th>Storage</th>
          </tr>
        </thead>
        <tbody>{cluster_rows}</tbody>
      </table>
    </div>

    <!-- Quick links -->
    <h2>Quick Links</h2>
    <div class="links">
      <a class="link-card" href="/docs" target="_blank">
        <div class="link-icon">📖</div>
        <div>
          <div class="link-title">Swagger UI</div>
          <div class="link-desc">Interactive API explorer — try every endpoint</div>
        </div>
        <div class="link-arrow">›</div>
      </a>
      <a class="link-card" href="/openapi.yaml" target="_blank">
        <div class="link-icon">📄</div>
        <div>
          <div class="link-title">OpenAPI YAML</div>
          <div class="link-desc">Download spec · import into Postman / Insomnia</div>
        </div>
        <div class="link-arrow">›</div>
      </a>
      <a class="link-card" href="/clusters" target="_blank">
        <div class="link-icon">🗂️</div>
        <div>
          <div class="link-title">Clusters API</div>
          <div class="link-desc">GET /clusters — full list as JSON</div>
        </div>
        <div class="link-arrow">›</div>
      </a>
      <a class="link-card" href="/health" target="_blank">
        <div class="link-icon">❤️</div>
        <div>
          <div class="link-title">Health Check</div>
          <div class="link-desc">GET /health — liveness probe endpoint</div>
        </div>
        <div class="link-arrow">›</div>
      </a>
    </div>

    <div class="footer">Observability Platform · running on port {config.app.port}</div>
  </div>
</body>
</html>"""


def create_app(config: Config, clusters_cfg=None, mcp_cfg=None) -> FastAPI:
    app = FastAPI(
        title="Observability Platform",
        description=(
            "Spec-driven multi-cluster Kubernetes observability API.\n\n"
            "Monitors pods, nodes, tenants (namespaces), and EFS/NFS storage "
            "across multiple ainext Kubernetes clusters.\n\n"
            "**Mock mode is active** — all responses contain realistic sample data."
            if config.mock_mode else
            "Spec-driven multi-cluster Kubernetes observability API. "
            "Monitors pods, nodes, tenants, and EFS/NFS storage across ainext clusters."
        ),
        version=config.app.version,
        lifespan=lifespan,
        openapi_tags=[
            {"name": "Health",    "description": "Liveness and readiness checks"},
            {"name": "Clusters",  "description": "Cluster-level overview and snapshot"},
            {"name": "Tenants",   "description": "Per-namespace (tenant) metrics and pod aggregations"},
            {"name": "Pods",      "description": "Pod detail with CPU/memory limits and utilization"},
            {"name": "Nodes",     "description": "Node capacity, utilization, and scheduled pods"},
            {"name": "Storage",   "description": "EFS/NFS PVC usage per tenant"},
            {"name": "Logs",      "description": "Pod log retrieval and live SSE streaming"},
        ],
    )

    app.state.config = config
    app.state.clusters_cfg = clusters_cfg
    app.state.mcp_cfg = mcp_cfg

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.app.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(ObservabilityError)
    async def observability_error_handler(request: Request, exc: ObservabilityError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    # ── Core routes ───────────────────────────────────────────────────────────
    app.include_router(clusters.router)
    app.include_router(tenants.router)
    app.include_router(pods.router)
    app.include_router(nodes.router)
    app.include_router(storage.router)
    app.include_router(logs.router)

    # ── Meta routes ───────────────────────────────────────────────────────────
    @app.get("/health", tags=["Health"])
    async def health() -> dict:
        return {"status": "ok", "mock_mode": config.mock_mode}

    @app.get("/", tags=["Health"], response_class=HTMLResponse, include_in_schema=False)
    async def root(request: Request) -> HTMLResponse:
        registry = request.app.state.registry
        clusters = registry.list_clusters()
        return HTMLResponse(_home_page(config, clusters))

    @app.get("/openapi.yaml", include_in_schema=False)
    async def openapi_yaml() -> Response:
        """Serve the OpenAPI spec as YAML (import into Postman / Swagger UI)."""
        import yaml
        spec = app.openapi()
        return Response(
            content=yaml.dump(spec, allow_unicode=True, sort_keys=False),
            media_type="application/yaml",
            headers={"Content-Disposition": 'attachment; filename="openapi.yaml"'},
        )

    return app
