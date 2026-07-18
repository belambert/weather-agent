"""Unit tests for the observability env-var gating logic."""

import importlib

import pytest

from weather_agent import config as config_module

_OBSERVABILITY_ENV_VARS = (
    "LANGFUSE_PUBLIC_KEY",
    "LANGFUSE_SECRET_KEY",
    "ARIZE_SPACE_ID",
    "ARIZE_API_KEY",
)


@pytest.fixture(autouse=True)
def _restore_config_module():
    # reloading config mutates the shared module object; put it back afterward
    # so it reflects the real environment again, not the last test's fake env
    yield
    importlib.reload(config_module)


def _reload_with_env(monkeypatch, **env):
    for key in _OBSERVABILITY_ENV_VARS:
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return importlib.reload(config_module)


def test_no_callbacks_enabled_by_default(monkeypatch):
    cfg = _reload_with_env(monkeypatch)
    assert cfg.ENABLED_CALLBACKS == []


def test_langfuse_enabled_when_both_keys_set(monkeypatch):
    cfg = _reload_with_env(monkeypatch, LANGFUSE_PUBLIC_KEY="pk", LANGFUSE_SECRET_KEY="sk")
    assert cfg.ENABLED_CALLBACKS == ["langfuse"]


def test_langfuse_not_enabled_with_partial_keys(monkeypatch):
    cfg = _reload_with_env(monkeypatch, LANGFUSE_PUBLIC_KEY="pk")
    assert cfg.ENABLED_CALLBACKS == []


def test_both_backends_enabled_independently(monkeypatch):
    cfg = _reload_with_env(
        monkeypatch,
        LANGFUSE_PUBLIC_KEY="pk",
        LANGFUSE_SECRET_KEY="sk",
        ARIZE_SPACE_ID="space",
        ARIZE_API_KEY="key",
    )
    assert set(cfg.ENABLED_CALLBACKS) == {"langfuse", "arize"}
