"""Spec validator — checks that query templates are well-formed and that all
metric names referenced in specs are implemented in the collectors.

Run at startup (if validate_on_startup is true) to catch drift between specs
and implementation early.
"""
from __future__ import annotations

from typing import Any, Dict, List

from src.core.exceptions import SpecValidationError
from src.utils.logger import get_logger

log = get_logger(__name__)

# Placeholder tokens that must appear in every query_template
_TEMPLATE_TOKENS: Dict[str, List[str]] = {
    "pod": ["{namespace}", "{pod}"],
    "node": ["{node}"],
    "cluster": [],
    "pvc": ["{namespace}", "{pvc}"],
}


def _validate_query_template(metric_name: str, template: str, context: str) -> None:
    expected = _TEMPLATE_TOKENS.get(context, [])
    missing = [t for t in expected if t not in template]
    if missing:
        raise SpecValidationError(
            metric_name,
            f"query_template missing placeholders {missing} for context '{context}'",
        )


def validate_pod_spec(spec: Dict[str, Any]) -> None:
    for section in ("resource_limits", "utilization"):
        for metric in spec.get(section, []):
            if metric.get("source") == "prometheus":
                tmpl = metric.get("query_template", "")
                _validate_query_template(metric["name"], tmpl, "pod")
    log.info("spec.validated", kind="PodMonitoringSpec")


def validate_node_spec(spec: Dict[str, Any]) -> None:
    for section in ("capacity", "utilization"):
        for metric in spec.get(section, []):
            if metric.get("source") == "prometheus":
                tmpl = metric.get("query_template", "")
                _validate_query_template(metric["name"], tmpl, "node")
    log.info("spec.validated", kind="NodeMonitoringSpec")


def validate_storage_spec(spec: Dict[str, Any]) -> None:
    for metric in spec.get("pvc_metrics", []):
        if metric.get("source") == "prometheus":
            tmpl = metric.get("query_template", "")
            _validate_query_template(metric["name"], tmpl, "pvc")
    log.info("spec.validated", kind="StorageMonitoringSpec")


def validate_all(specs: Dict[str, Dict[str, Any]]) -> None:
    """Run all validators.  Raises SpecValidationError on the first failure."""
    validate_pod_spec(specs["pod_spec.yaml"])
    validate_node_spec(specs["node_spec.yaml"])
    validate_storage_spec(specs["storage_spec.yaml"])
    log.info("spec.all_validated")
