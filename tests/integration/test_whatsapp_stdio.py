from __future__ import annotations

import pytest

pytestmark = pytest.mark.integration

# Tool names of whatsapp-mcp 0.3.0 (git HEAD before the package move).
WHATSAPP_READ_TOOLS = {
    "whatsapp_check_connection",
    "whatsapp_load_messages",
    "whatsapp_search_contacts",
    "whatsapp_list_chats",
    "whatsapp_get_chat",
    "whatsapp_get_direct_chat_by_contact",
    "whatsapp_get_contact_chats",
    "whatsapp_get_last_interaction",
    "whatsapp_list_messages",
    "whatsapp_get_message_context",
    "whatsapp_download_media",
    "whatsapp_request_history",
}
WHATSAPP_SEND_TOOLS = {
    "whatsapp_send_message",
    "whatsapp_send_file",
    "whatsapp_send_audio_message",
}


def _by_id(responses):
    return {msg["id"]: msg for msg in responses if "id" in msg}


def _config(temp_config, tmp_path, *, allow_send=False):
    data = {
        "data_dir": str(tmp_path / "data"),
        "media_dir": str(tmp_path / "media"),
        "allow_send": allow_send,
    }
    if allow_send:
        data["allowed_recipients"] = ["5511999990000"]
    return temp_config(data)


def test_whatsapp_stdio_initialize_and_tools_list(stdio_session, temp_config, tmp_path):
    cfg = _config(temp_config, tmp_path)
    responses, proc = stdio_session("whatsapp", {"WHATSAPP_MCP_CONFIG": str(cfg)})
    assert proc.returncode == 0, proc.stderr
    msgs = _by_id(responses)
    assert msgs[1]["result"]["serverInfo"]["name"] == "whatsapp"
    assert {t["name"] for t in msgs[2]["result"]["tools"]} == WHATSAPP_READ_TOOLS


def test_whatsapp_stdio_allow_send_tools_list(stdio_session, temp_config, tmp_path):
    cfg = _config(temp_config, tmp_path, allow_send=True)
    responses, proc = stdio_session("whatsapp", {"WHATSAPP_MCP_CONFIG": str(cfg)})
    assert proc.returncode == 0, proc.stderr
    msgs = _by_id(responses)
    assert {t["name"] for t in msgs[2]["result"]["tools"]} == WHATSAPP_READ_TOOLS | WHATSAPP_SEND_TOOLS


def test_whatsapp_start_fails_cleanly_without_config(run_cli):
    res = run_cli("mcp", "start", "whatsapp", env={"WHATSAPP_MCP_CONFIG": "/nonexistent/config.json"}, timeout=30)
    assert res.returncode == 1
    assert "cannot start whatsapp" in res.stderr


def test_whatsapp_login_hook_without_config(run_cli):
    res = run_cli("login", "whatsapp", env={"WHATSAPP_MCP_CONFIG": "/nonexistent/config.json"}, timeout=30)
    assert res.returncode == 1
    assert "login whatsapp" in res.stderr
