from __future__ import annotations

import json

import pytest

from llm_toolbox import cli, registry


@pytest.fixture
def no_config_env(monkeypatch):
    for name in ("ACTUAL_MCP_CONFIG", "WOODPECKER_MCP_CONFIG", "VIKUNJA_MCP_CONFIG", "WHATSAPP_MCP_CONFIG"):
        monkeypatch.delenv(name, raising=False)


def test_build_parser_parses_commands():
    parser = cli.build_parser()
    args = parser.parse_args(["mcp", "start", "woodpecker", "--lazy"])
    assert (args.command, args.mcp_command, args.name, args.lazy) == ("mcp", "start", "woodpecker", True)
    args = parser.parse_args(["doctor", "--json", "--probe"])
    assert (args.command, args.json, args.probe) == ("doctor", True, True)


def test_extra_installed_branches(monkeypatch):
    assert cli.extra_installed(registry.ServerSpec(name="x", module="m", extra="")) is True
    assert cli.extra_installed(registry.ServerSpec(name="x", module="m", extra="woodpecker")) is True
    monkeypatch.setattr(cli.importlib.util, "find_spec", lambda name: None)
    assert cli.extra_installed(registry.ServerSpec(name="x", module="m", extra="actual")) is False

    def boom(name):
        msg = "bad spec"
        raise ValueError(msg)

    monkeypatch.setattr(cli.importlib.util, "find_spec", boom)
    assert cli.extra_installed(registry.ServerSpec(name="x", module="m", extra="actual")) is False


def test_extra_installed_real_optional_modules():
    import importlib.util

    assert cli.extra_installed(registry.get("actual-budget")) is (importlib.util.find_spec("actual") is not None)
    assert cli.extra_installed(registry.get("woodpecker")) is True


def test_server_module_available_branches(monkeypatch):
    assert cli.server_module_available(registry.get("woodpecker")) is True
    assert (
        cli.server_module_available(registry.ServerSpec(name="x", module="llm_toolbox.servers.nope", extra="")) is False
    )

    def boom(name):
        msg = "bad"
        raise ImportError(msg)

    monkeypatch.setattr(cli.importlib.util, "find_spec", boom)
    assert cli.server_module_available(registry.get("woodpecker")) is False


def test_config_state_valid_and_invalid(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"base_url": "https://example", "token": "tok"}))
    monkeypatch.setenv("WOODPECKER_MCP_CONFIG", str(path))
    state = cli.config_state(registry.get("woodpecker"))
    assert state == {"path": str(path), "exists": True, "valid": True, "error": None}
    monkeypatch.setenv("WOODPECKER_MCP_CONFIG", str(tmp_path / "missing.json"))
    state = cli.config_state(registry.get("woodpecker"))
    assert state["valid"] is False
    assert state["exists"] is False


def test_main_mcp_list_json_and_plain(capsys, no_config_env):
    assert cli.main(["mcp", "list", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert len(rows) == 7
    assert cli.main(["mcp", "list"]) == 0
    out = capsys.readouterr().out
    assert "woodpecker\textra=woodpecker:yes\tconfig=" in out


def test_main_config_command(capsys, tmp_path, monkeypatch, no_config_env):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"base_url": "https://x", "token": "secret"}))
    monkeypatch.setenv("WOODPECKER_MCP_CONFIG", str(path))
    assert cli.main(["config", "woodpecker"]) == 0
    out = capsys.readouterr().out
    assert "secret" not in out
    assert '"token": "***"' in out
    assert cli.main(["config", "nope"]) == 2
    assert "unknown server" in capsys.readouterr().err
    monkeypatch.setenv("WOODPECKER_MCP_CONFIG", str(tmp_path / "missing.json"))
    assert cli.main(["config", "woodpecker"]) == 1


def test_main_doctor_json_and_text(capsys, no_config_env):
    assert cli.main(["doctor", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert len(rows) == 7
    assert cli.main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "woodpecker\textra=woodpecker:yes\tserver=yes\tconfig=" in out
    assert "system_bins" not in out


def test_main_start_unknown_and_child_without_lazy(capsys):
    assert cli.main(["mcp", "start", "nope"]) == 2
    assert "unknown server" in capsys.readouterr().err
    assert cli.main(["mcp", "start", "woodpecker", "--", "true"]) == 2
    assert "requires --lazy" in capsys.readouterr().err


def test_main_start_missing_extra_is_clear(capsys, monkeypatch):
    monkeypatch.setattr(cli, "extra_installed", lambda spec: False)
    assert cli.main(["mcp", "start", "whatsapp"]) == 1
    err = capsys.readouterr().err
    assert "cannot start whatsapp" in err
    assert "extra 'whatsapp' is not installed" in err


def test_main_login_unknown_and_missing_whatsapp(capsys):
    assert cli.main(["login", "woodpecker"]) == 2
    assert "no login" in capsys.readouterr().err
    assert cli.main(["login", "whatsapp"]) == 1
    assert "login whatsapp" in capsys.readouterr().err


def test_main_rejects_child_after_non_mcp(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["config", "woodpecker", "--", "true"])
    assert exc.value.code == 2


def test_probe_oserror_returns_error(monkeypatch):
    def boom(*args, **kwargs):
        msg = "cannot spawn"
        raise OSError(msg)

    monkeypatch.setattr(cli.subprocess, "Popen", boom)
    result = cli._probe(registry.get("woodpecker"))
    assert result == {"ok": False, "error": "cannot spawn"}
