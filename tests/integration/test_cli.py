from __future__ import annotations

import pytest

pytestmark = pytest.mark.integration

import json
import sys
from pathlib import Path

FAKE_CHILD = """\
import json, sys
for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg:
        continue
    if msg.get("method") == "initialize":
        result = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                  "serverInfo": {"name": "fake", "version": "1"}}
    elif msg.get("method") == "tools/list":
        result = {"tools": [{"name": "fake_tool", "description": "d",
                             "inputSchema": {"type": "object"}}]}
    else:
        result = {}
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}) + "\\n")
    sys.stdout.flush()
"""


def test_version(run_cli):
    res = run_cli("--version")
    assert res.returncode == 0
    assert "3.0.3" in res.stdout


def test_mcp_list_json_lists_all_seven(run_cli):
    res = run_cli("mcp", "list", "--json")
    assert res.returncode == 0, res.stderr
    rows = json.loads(res.stdout)
    names = {row["name"] for row in rows}
    assert names == {
        "actual-budget",
        "woodpecker",
        "vikunja",
        "whatsapp",
        "audio-transcribe",
        "document-ocr",
        "storyboard-video",
    }
    by_name = {row["name"]: row for row in rows}
    assert by_name["whatsapp"]["lazy_idle_seconds"] == 0
    assert by_name["woodpecker"]["extra_installed"] is True
    for row in rows:
        assert set(row) >= {"name", "module", "extra", "extra_installed", "config", "lazy_idle_seconds"}
        assert set(row["config"]) == {"path", "exists", "valid", "error"}


def test_mcp_list_plain(run_cli):
    res = run_cli("mcp", "list")
    assert res.returncode == 0
    for name in (
        "actual-budget",
        "woodpecker",
        "vikunja",
        "whatsapp",
        "audio-transcribe",
        "document-ocr",
        "storyboard-video",
    ):
        assert name in res.stdout


def test_unknown_server_exit_2(run_cli):
    assert run_cli("mcp", "start", "nope").returncode == 2
    assert run_cli("config", "nope").returncode == 2
    assert run_cli("login", "woodpecker").returncode == 2


def test_child_argv_without_lazy_is_rejected(run_cli):
    assert run_cli("mcp", "start", "woodpecker", "--", "true").returncode == 2


def test_config_redacts_woodpecker_token(run_cli, temp_config):
    path = temp_config({"base_url": "https://woodpecker.example", "token": "super-secret-token"})
    res = run_cli("config", "woodpecker", env={"WOODPECKER_MCP_CONFIG": str(path)})
    assert res.returncode == 0, res.stderr
    assert "super-secret-token" not in res.stdout
    assert "super-secret-token" not in res.stderr
    data = json.loads(res.stdout)
    assert data["valid"] is True
    assert data["exists"] is True
    assert data["path"] == str(path)
    assert data["config"] == {"base_url": "https://woodpecker.example", "token": "***"}


def test_config_redacts_actual_secrets(run_cli, temp_config):
    path = temp_config(
        {
            "server_url": "https://actual.example",
            "password": "hunter2",
            "file": "budget.zip",
            "encryption_password": "enc-secret",
        }
    )
    res = run_cli("config", "actual-budget", env={"ACTUAL_MCP_CONFIG": str(path)})
    assert res.returncode == 0, res.stderr
    assert "hunter2" not in res.stdout
    assert "enc-secret" not in res.stdout
    data = json.loads(res.stdout)
    assert data["config"]["password"] == "***"
    assert data["config"]["encryption_password"] == "***"
    assert data["config"]["file"] == "budget.zip"
    assert data["config"]["server_url"] == "https://actual.example"


def test_config_missing_file(run_cli):
    res = run_cli("config", "woodpecker", env={"WOODPECKER_MCP_CONFIG": "/nonexistent/config.json"})
    assert res.returncode == 1
    data = json.loads(res.stdout)
    assert data["valid"] is False
    assert data["exists"] is False
    assert "not found" in data["error"]


def test_config_invalid_json(run_cli, temp_config):
    path = temp_config("{not json", filename="bad.json")
    res = run_cli("config", "vikunja", env={"VIKUNJA_MCP_CONFIG": str(path)})
    assert res.returncode == 1
    data = json.loads(res.stdout)
    assert data["valid"] is False
    assert "not valid JSON" in data["error"]


def test_config_missing_required_field(run_cli, temp_config):
    path = temp_config({"base_url": "https://vikunja.example"})
    res = run_cli("config", "vikunja", env={"VIKUNJA_MCP_CONFIG": str(path)})
    assert res.returncode == 1
    data = json.loads(res.stdout)
    assert data["valid"] is False
    assert "token" in data["error"]


def test_config_env_only_server(run_cli):
    res = run_cli("config", "audio-transcribe", env={"LAZY_MCP_CACHE_DIR": ""})
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["valid"] is True
    assert data["path"] is None
    assert data["config"] == {}


def test_doctor_json(run_cli, temp_config):
    cfg = temp_config({"base_url": "https://woodpecker.example", "token": "tok"})
    res = run_cli("doctor", "--json", env={"WOODPECKER_MCP_CONFIG": str(cfg)})
    assert res.returncode == 0, res.stderr
    rows = {row["name"]: row for row in json.loads(res.stdout)}
    assert len(rows) == 7
    assert rows["woodpecker"]["config"]["valid"] is True
    assert rows["document-ocr"]["system_bins"] == {"tesseract": rows["document-ocr"]["system_bins"]["tesseract"]}


def test_doctor_probe_woodpecker(run_cli, temp_config):
    cfg = temp_config({"base_url": "https://woodpecker.example", "token": "tok"})
    res = run_cli("doctor", "--json", "--probe", env={"WOODPECKER_MCP_CONFIG": str(cfg)}, timeout=120)
    assert res.returncode == 0, res.stderr
    rows = {row["name"]: row for row in json.loads(res.stdout)}
    probe = rows["woodpecker"]["probe"]
    assert probe["ok"] is True, probe
    assert "woodpecker_orgs" in probe["tools"]
    assert rows["actual-budget"]["probe"]["ok"] is False


def test_lazy_start_uses_child_argv_and_writes_cache(run_cli, tmp_path):
    child = tmp_path / "fake_mcp.py"
    child.write_text(FAKE_CHILD)
    cache_dir = tmp_path / "cache"
    res = run_cli(
        "mcp",
        "start",
        "woodpecker",
        "--lazy",
        "--refresh",
        "--",
        sys.executable,
        str(child),
        env={"LAZY_MCP_CACHE_DIR": str(cache_dir)},
        timeout=120,
    )
    assert res.returncode == 0, res.stderr
    cache = cache_dir / "woodpecker-latest.json"
    assert cache.is_file()
    data = json.loads(cache.read_text())
    assert data["name"] == "woodpecker"
    assert [t["name"] for t in data["tools"]] == ["fake_tool"]
    assert data["image"] == str(Path(child))


def test_login_whatsapp_missing_module_reports_error(run_cli):
    res = run_cli("login", "whatsapp")
    assert res.returncode in (0, 1)
    if res.returncode == 1:
        assert "llm-toolbox: login whatsapp:" in res.stderr
