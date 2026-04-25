"""Unit tests for the spec engine loader and validator."""
import pytest
from pathlib import Path
from src.spec_engine.loader import SpecRegistry
from src.spec_engine.validator import validate_all
from src.core.exceptions import SpecValidationError


def test_load_all_specs():
    registry = SpecRegistry("specs/")
    registry.load_all()
    assert registry.pod_spec["kind"] == "PodMonitoringSpec"
    assert registry.node_spec["kind"] == "NodeMonitoringSpec"
    assert registry.tenant_spec["kind"] == "TenantMonitoringSpec"
    assert registry.cluster_spec["kind"] == "ClusterMonitoringSpec"
    assert registry.storage_spec["kind"] == "StorageMonitoringSpec"


def test_specs_have_version():
    registry = SpecRegistry("specs/")
    registry.load_all()
    for name in ["pod_spec.yaml", "node_spec.yaml", "tenant_spec.yaml"]:
        assert registry.get(name)["version"] == "1.0"


def test_validate_all_passes():
    registry = SpecRegistry("specs/")
    registry.load_all()
    validate_all(registry._specs)   # should not raise


def test_missing_spec_directory():
    registry = SpecRegistry("/nonexistent/path/")
    with pytest.raises(SpecValidationError):
        registry.load_all()


def test_get_unloaded_spec_raises():
    registry = SpecRegistry("specs/")
    with pytest.raises(SpecValidationError, match="not loaded"):
        registry.get("pod_spec.yaml")
