"""Spec loader — reads YAML spec files and exposes them as typed dicts.

Specs are the source of truth for what the platform collects. The loader
validates that each file has the required top-level keys before returning.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from src.core.exceptions import SpecValidationError
from src.utils.config_loader import load_yaml
from src.utils.logger import get_logger

log = get_logger(__name__)

REQUIRED_KEYS: Dict[str, list] = {
    "pod_spec.yaml":     ["version", "kind", "description"],
    "node_spec.yaml":    ["version", "kind", "description"],
    "tenant_spec.yaml":  ["version", "kind", "description"],
    "cluster_spec.yaml": ["version", "kind", "description"],
    "storage_spec.yaml": ["version", "kind", "description"],
}


class SpecRegistry:
    """In-memory registry of all loaded specs."""

    def __init__(self, specs_dir: str) -> None:
        self._dir = Path(specs_dir)
        self._specs: Dict[str, Dict[str, Any]] = {}

    def load_all(self) -> None:
        """Load every recognised spec file from the spec directory."""
        for filename in REQUIRED_KEYS:
            path = self._dir / filename
            if not path.exists():
                raise SpecValidationError(filename, f"File not found at {path}")
            self._load(filename, path)
        log.info("spec_registry.loaded", specs=list(self._specs.keys()))

    def _load(self, name: str, path: Path) -> None:
        data = load_yaml(path)
        self._validate(name, data)
        self._specs[name] = data
        log.debug("spec_loaded", name=name, version=data.get("version"))

    def _validate(self, name: str, data: Dict[str, Any]) -> None:
        required = REQUIRED_KEYS.get(name, ["version", "kind"])
        missing = [k for k in required if k not in data]
        if missing:
            raise SpecValidationError(name, f"Missing required keys: {missing}")

    def get(self, name: str) -> Dict[str, Any]:
        """Return a loaded spec by filename."""
        if name not in self._specs:
            raise SpecValidationError(name, "Spec not loaded — call load_all() first")
        return self._specs[name]

    @property
    def pod_spec(self) -> Dict[str, Any]:
        return self.get("pod_spec.yaml")

    @property
    def node_spec(self) -> Dict[str, Any]:
        return self.get("node_spec.yaml")

    @property
    def tenant_spec(self) -> Dict[str, Any]:
        return self.get("tenant_spec.yaml")

    @property
    def cluster_spec(self) -> Dict[str, Any]:
        return self.get("cluster_spec.yaml")

    @property
    def storage_spec(self) -> Dict[str, Any]:
        return self.get("storage_spec.yaml")
