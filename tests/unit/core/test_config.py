from __future__ import annotations

import json

import pytest

from llm_toolbox import config, registry


@pytest.fixture
def woodpecker():
    return registry.get("woodpecker")


def test_config_path_uses_env_then_default(monkeypatch, woodpecker, tmp_path):
    path = tmp_path / "from-env.json"
    monkeypatch.setenv("WOODPECKER_MCP_CONFIG", str(path))
    assert config.config_path(woodpecker) == str(path)
    monkeypatch.delenv("WOODPECKER_MCP_CONFIG")
    assert config.config_path(woodpecker) == "/config/config.json"


def test_redact_masks_secrets_recursively():
    raw = {
        "base_url": "https://example",
        "token": "secret-token",
        "nested": {"api_password": "pw", "list": [{"secret_key": "s"}, "plain"]},
    }
    out = config.redact(raw)
    assert out["token"] == "***"
    assert out["nested"]["api_password"] == "***"
    assert out["nested"]["list"][0]["secret_key"] == "***"
    assert out["nested"]["list"][1] == "plain"
    assert out["base_url"] == "https://example"


def test_load_rejects_env_only_server(woodpecker):
    with pytest.raises(config.ConfigError, match="no config file"):
        config.load(registry.get("audio-transcribe"))


def test_load_missing_file(woodpecker, tmp_path):
    with pytest.raises(config.ConfigError, match="not found"):
        config.load(woodpecker, tmp_path / "missing.json")


def test_load_invalid_json(woodpecker, tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{broken")
    with pytest.raises(config.ConfigError, match="not valid JSON"):
        config.load(woodpecker, path)


def test_load_non_object_json(woodpecker, tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(["not", "an", "object"]))
    with pytest.raises(config.ConfigError, match="JSON object"):
        config.load(woodpecker, path)


def test_load_missing_required_fields(woodpecker, tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"base_url": "https://example"}))
    with pytest.raises(config.ConfigError, match="token"):
        config.load(woodpecker, path)


def test_resolve_env_only(monkeypatch):
    monkeypatch.delenv("LAZY_MCP_CACHE_DIR", raising=False)
    resolved = config.resolve(registry.get("audio-transcribe"))
    assert resolved == config.ResolvedConfig(path=None, exists=False, valid=True, error=None, redacted={})


def test_resolve_valid_redacts(woodpecker, tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"base_url": "https://example", "token": "tok"}))
    resolved = config.resolve(woodpecker, path)
    assert resolved.valid is True
    assert resolved.exists is True
    assert resolved.redacted == {"base_url": "https://example", "token": "***"}


def test_resolve_invalid_reports_error(woodpecker, tmp_path):
    resolved = config.resolve(woodpecker, tmp_path / "missing.json")
    assert resolved.valid is False
    assert resolved.exists is False
    assert resolved.redacted is None
    assert "not found" in resolved.error
