from __future__ import annotations

import json
from pathlib import Path

import pytest

from llm_toolbox.servers.actual_budget.config import ActualConfig, ConfigError, load_config


def test_load_config_minimal(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"server_url": "http://x:5006", "password": "pw", "file": "my-budget"}))
    cfg = load_config(path)
    assert cfg == ActualConfig(server_url="http://x:5006", password="pw", file="my-budget")
    assert cfg.data_dir == "/data"
    assert cfg.encryption_password is None
    assert cfg.cert is True


def test_load_config_optional_fields_and_repr_hides_secrets(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "server_url": "http://x:5006",
                "password": "pw",
                "file": "budget",
                "encryption_password": "enc",
                "data_dir": "/tmp/data",
                "cert": "/certs/ca.pem",
            }
        )
    )
    cfg = load_config(path)
    assert cfg.data_dir == "/tmp/data"
    assert cfg.cert == "/certs/ca.pem"
    text = repr(cfg)
    assert "pw" not in text
    assert "enc" not in text


def test_load_config_non_bool_cert_defaults_to_true(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({"server_url": "http://x:5006", "password": "pw", "file": "budget", "cert": 123})
    )
    assert load_config(path).cert is True


def test_load_config_env_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"server_url": "http://x:5006", "password": "pw", "file": "budget"}))
    monkeypatch.setenv("ACTUAL_MCP_CONFIG", str(path))
    assert load_config().server_url == "http://x:5006"


def test_load_config_missing_field(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"server_url": "http://x:5006"}))
    with pytest.raises(ConfigError) as exc:
        load_config(path)
    assert "password" in str(exc.value) and "file" in str(exc.value)


def test_load_config_missing_file():
    with pytest.raises(ConfigError) as exc:
        load_config("/nonexistent/config.json")
    assert "not found" in str(exc.value)


def test_load_config_invalid_json(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text("{not json")
    with pytest.raises(ConfigError) as exc:
        load_config(path)
    assert "not valid JSON" in str(exc.value)


def test_load_config_non_object_json(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text("[1, 2]")
    with pytest.raises(ConfigError) as exc:
        load_config(path)
    assert "JSON object" in str(exc.value)


def test_default_config_path_used(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("ACTUAL_MCP_CONFIG", raising=False)
    with pytest.raises(ConfigError) as exc:
        load_config()
    assert "/config/config.json" in str(exc.value)
