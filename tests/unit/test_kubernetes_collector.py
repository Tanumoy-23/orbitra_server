"""Unit tests for Kubernetes collector helpers."""
import pytest
from src.collectors.kubernetes_collector import _parse_cpu, _parse_memory


@pytest.mark.parametrize("value,expected", [
    ("500m", 500.0),
    ("1", 1000.0),
    ("2.5", 2500.0),
    ("100m", 100.0),
    (None, None),
])
def test_parse_cpu(value, expected):
    assert _parse_cpu(value) == expected


@pytest.mark.parametrize("value,expected", [
    ("1Ki", 1024.0),
    ("1Mi", 1024 ** 2),
    ("1Gi", 1024 ** 3),
    ("512Mi", 512 * 1024 ** 2),
    ("100", 100.0),
    (None, None),
])
def test_parse_memory(value, expected):
    assert _parse_memory(value) == expected
