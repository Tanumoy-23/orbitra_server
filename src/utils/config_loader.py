"""Configuration loading with YAML + environment variable substitution."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from pydantic import BaseModel, field_validator

from src.core.exceptions import ConfigurationError


# ─── YAML helper ─────────────────────────────────────────────────────────────

def _expand_env(content: str) -> str:
    """Replace ${VAR} and $VAR placeholders with environment variable values."""
    def replace(match: re.Match) -> str:
        var = match.group(1) or match.group(2)
        value = os.environ.get(var)
        if value is None:
            return match.group(0)   # leave unchanged if not set
        return value

    return re.sub(r"\$\{(\w+)\}|\$(\w+)", replace, content)


def load_yaml(path: str | Path) -> Dict[str, Any]:
    """Load a YAML file and expand environment variables in all string values."""
    p = Path(path)
    if not p.exists():
        raise ConfigurationError(f"Config file not found: {path}")
    raw = p.read_text(encoding="utf-8")
    expanded = _expand_env(raw)
    return yaml.safe_load(expanded) or {}


# ─── Pydantic config models ───────────────────────────────────────────────────

class AppConfig(BaseModel):
    name: str = "Observability Platform"
    version: str = "1.0.0"
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "INFO"
    cors_origins: List[str] = ["*"]


class CollectionConfig(BaseModel):
    interval_seconds: int = 60
    timeout_seconds: int = 30
    retry_attempts: int = 3
    retry_delay_seconds: int = 5


class ApiConfig(BaseModel):
    pagination_default_limit: int = 50
    pagination_max_limit: int = 500
    log_stream_max_lines: int = 1000
    cache_ttl_seconds: int = 30


class Config(BaseModel):
    app: AppConfig = AppConfig()
    collection: CollectionConfig = CollectionConfig()
    api: ApiConfig = ApiConfig()
    clusters_config_file: str = "config/clusters.yaml"
    mcp_config_file: str = "config/mcp_servers.yaml"
    specs_directory: str = "specs/"
    validate_specs_on_startup: bool = True
    mock_mode: bool = False


class ClusterConfig(BaseModel):
    name: str
    display_name: str = ""
    api_server: str
    kubeconfig_path: str
    context: str
    prometheus_url: str
    labels: Dict[str, str] = {}
    tenant_namespaces: List[str] = []
    storage_classes: List[str] = []

    @field_validator("display_name", mode="before")
    @classmethod
    def default_display_name(cls, v: str, info: Any) -> str:
        return v or info.data.get("name", "")


class ClustersConfig(BaseModel):
    clusters: List[ClusterConfig] = []


class MCPServerConfig(BaseModel):
    enabled: bool = True
    transport: str = "stdio"              # stdio | sse
    command: Optional[str] = None         # for stdio
    args: List[str] = []
    env: Dict[str, str] = {}
    url: Optional[str] = None             # for sse
    fallback_to_direct_api: bool = True


class OpenSearchDirectConfig(BaseModel):
    url: str = "http://localhost:9200"
    username: str = ""
    password: str = ""
    verify_ssl: bool = False
    index_patterns: Dict[str, str] = {"logs": "logs-*", "metrics": "metrics-*"}


class PrometheusDirectConfig(BaseModel):
    default_timeout_seconds: int = 30
    default_step: str = "60s"


class MCPConfig(BaseModel):
    kubernetes: MCPServerConfig = MCPServerConfig()
    prometheus: MCPServerConfig = MCPServerConfig()
    opensearch: MCPServerConfig = MCPServerConfig()
    opensearch_direct: OpenSearchDirectConfig = OpenSearchDirectConfig()
    prometheus_direct: PrometheusDirectConfig = PrometheusDirectConfig()


# ─── Loader functions ─────────────────────────────────────────────────────────

def load_config(path: str = "config/config.yaml") -> Config:
    data = load_yaml(path)
    return Config(
        app=AppConfig(**data.get("app", {})),
        collection=CollectionConfig(**data.get("collection", {})),
        api=ApiConfig(**data.get("api", {})),
        clusters_config_file=data.get("clusters", {}).get("config_file", "config/clusters.yaml"),
        mcp_config_file=data.get("mcp", {}).get("config_file", "config/mcp_servers.yaml"),
        specs_directory=data.get("specs", {}).get("directory", "specs/"),
        validate_specs_on_startup=data.get("specs", {}).get("validate_on_startup", True),
        mock_mode=data.get("mock_mode", False),
    )


def load_clusters(path: str) -> ClustersConfig:
    data = load_yaml(path)
    return ClustersConfig(clusters=[ClusterConfig(**c) for c in data.get("clusters", [])])


def load_mcp_config(path: str) -> MCPConfig:
    data = load_yaml(path)
    return MCPConfig(
        kubernetes=MCPServerConfig(**data.get("mcp_servers", {}).get("kubernetes", {})),
        prometheus=MCPServerConfig(**data.get("mcp_servers", {}).get("prometheus", {})),
        opensearch=MCPServerConfig(**data.get("mcp_servers", {}).get("opensearch", {})),
        opensearch_direct=OpenSearchDirectConfig(
            **data.get("opensearch_direct", {})
        ),
        prometheus_direct=PrometheusDirectConfig(
            **data.get("prometheus_direct", {})
        ),
    )
