"""Unit tests for configuration loading."""
import os
import pytest
from src.utils.config_loader import load_config, load_yaml, _expand_env


def test_expand_env_substitution(monkeypatch):
    monkeypatch.setenv("MY_VAR", "hello")
    result = _expand_env("value: ${MY_VAR}")
    assert result == "value: hello"


def test_expand_env_missing_var_unchanged():
    result = _expand_env("value: ${NONEXISTENT_VAR_XYZ}")
    assert "${NONEXISTENT_VAR_XYZ}" in result


def test_load_config_defaults():
    cfg = load_config("config/config.yaml")
    assert cfg.app.port == 8000
    assert cfg.collection.interval_seconds == 60
    assert cfg.validate_specs_on_startup is True


def test_load_config_missing_file():
    from src.core.exceptions import ConfigurationError
    with pytest.raises(ConfigurationError):
        load_config("/nonexistent/config.yaml")
