"""Custom exception hierarchy for the observability platform."""
from __future__ import annotations


class ObservabilityError(Exception):
    """Base class for all platform errors."""


class ClusterNotFoundError(ObservabilityError):
    def __init__(self, cluster: str) -> None:
        super().__init__(f"Cluster '{cluster}' is not registered in clusters.yaml")
        self.cluster = cluster


class TenantNotFoundError(ObservabilityError):
    def __init__(self, cluster: str, namespace: str) -> None:
        super().__init__(f"Tenant '{namespace}' not found in cluster '{cluster}'")
        self.cluster = cluster
        self.namespace = namespace


class PodNotFoundError(ObservabilityError):
    def __init__(self, cluster: str, namespace: str, pod: str) -> None:
        super().__init__(f"Pod '{pod}' not found in {cluster}/{namespace}")
        self.cluster = cluster
        self.namespace = namespace
        self.pod = pod


class NodeNotFoundError(ObservabilityError):
    def __init__(self, cluster: str, node: str) -> None:
        super().__init__(f"Node '{node}' not found in cluster '{cluster}'")
        self.cluster = cluster
        self.node = node


class CollectorError(ObservabilityError):
    """Raised when a collector fails to fetch data from an upstream."""
    def __init__(self, collector: str, message: str) -> None:
        super().__init__(f"[{collector}] {message}")
        self.collector = collector


class MCPConnectionError(ObservabilityError):
    """Raised when connecting to an MCP server fails."""
    def __init__(self, server: str, message: str) -> None:
        super().__init__(f"MCP server '{server}' unavailable: {message}")
        self.server = server


class SpecValidationError(ObservabilityError):
    """Raised when a spec file is malformed or fails validation."""
    def __init__(self, spec_file: str, message: str) -> None:
        super().__init__(f"Spec '{spec_file}' is invalid: {message}")
        self.spec_file = spec_file


class ConfigurationError(ObservabilityError):
    """Raised when required configuration is missing or invalid."""
