from __future__ import annotations

import functools
from pathlib import Path
from types import SimpleNamespace

import anyio

from llm_toolbox.servers.whatsapp import audio
from llm_toolbox.servers.whatsapp.config import WhatsAppConfig
from llm_toolbox.servers.whatsapp.server import UNTRUSTED, App, build_server
from llm_toolbox.servers.whatsapp.store import Store
from tests.unit.servers.whatsapp._fakes import FakeClient

PN = "5511999990000"
CHAT = f"{PN}@s.whatsapp.net"

READ_TOOLS = (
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
    "whatsapp_load_messages",
)
SEND_TOOLS = ("whatsapp_send_message", "whatsapp_send_file", "whatsapp_send_audio_message")


def tools_of(config: WhatsAppConfig) -> dict:
    mcp = build_server(config, client_factory=lambda cfg, store: None)
    return {t.name: t for t in anyio.run(mcp.list_tools)}


def test_read_only_registers_no_send_tools():
    names = tools_of(WhatsAppConfig(data_dir="/tmp/wa-test", media_dir="/tmp"))
    assert "whatsapp_check_connection" in names
    for tool in READ_TOOLS:
        assert tool in names, sorted(names)
    for tool in SEND_TOOLS:
        assert tool not in names, sorted(names)


def test_allow_send_registers_send_tools():
    names = tools_of(WhatsAppConfig(data_dir="/tmp/wa-test", media_dir="/tmp", allow_send=True))
    for tool in SEND_TOOLS:
        assert tool in names, sorted(names)
    assert len(names) == len(READ_TOOLS) + len(SEND_TOOLS) + 1


def test_message_content_is_flagged_untrusted():
    tools = tools_of(WhatsAppConfig(data_dir="/tmp/wa-test", media_dir="/tmp"))
    for name in READ_TOOLS:
        assert tools[name].description.endswith(UNTRUSTED), (name, tools[name].description)
    assert "connected" in tools["whatsapp_check_connection"].description.lower()
    # send results are ours, not third-party data
    send = tools_of(WhatsAppConfig(data_dir="/tmp/wa-test", media_dir="/tmp", allow_send=True))
    for name in SEND_TOOLS:
        assert UNTRUSTED not in send[name].description, name


def _ctx(config, store, client):
    return SimpleNamespace(request_context=SimpleNamespace(lifespan_context=App(config, store, client)))


def _call(mcp, ctx, name, **kwargs):
    return anyio.run(functools.partial(mcp._tool_manager._tools[name].fn, ctx, **kwargs))


def test_read_tool_wrappers(tmp_path):
    cfg = WhatsAppConfig(data_dir=str(tmp_path / "data"), media_dir=str(tmp_path / "media"))
    Path(cfg.media_dir).mkdir()
    store = Store(cfg.data_dir)
    store.add_message(id="M1", chat_jid=CHAT, sender=CHAT, content="hi", timestamp="2024-01-01T10:00:00Z")
    store.add_message(
        id="MEDIA1",
        chat_jid=CHAT,
        sender=CHAT,
        content="",
        timestamp="2024-01-02T10:00:00Z",
        media_type="image",
        filename="a.jpg",
        file_length=4,
        raw=b"raw",
    )
    client = FakeClient()
    mcp = build_server(cfg, client_factory=lambda config, s: client)
    ctx = _ctx(cfg, store, client)
    assert _call(mcp, ctx, "whatsapp_check_connection")["connected"] is True
    assert _call(mcp, ctx, "whatsapp_load_messages", timeout_seconds=1, settle_seconds=1)["settled"] is True
    assert _call(mcp, ctx, "whatsapp_search_contacts", query="55")["contacts"][0]["jid"] == CHAT
    assert _call(mcp, ctx, "whatsapp_list_chats")["chats"][0]["jid"] == CHAT
    assert _call(mcp, ctx, "whatsapp_get_chat", chat_jid=CHAT)["jid"] == CHAT
    assert _call(mcp, ctx, "whatsapp_get_direct_chat_by_contact", phone_number=PN)["jid"] == CHAT
    assert _call(mcp, ctx, "whatsapp_get_contact_chats", jid=CHAT)["chats"]
    assert _call(mcp, ctx, "whatsapp_get_last_interaction", jid=CHAT)["id"] == "MEDIA1"
    assert _call(mcp, ctx, "whatsapp_list_messages")["messages"]
    assert _call(mcp, ctx, "whatsapp_get_message_context", message_id="M1")["message"]["id"] == "M1"
    out = _call(mcp, ctx, "whatsapp_download_media", message_id="MEDIA1", chat_jid=CHAT)
    assert Path(out["path"]).read_bytes() == b"media-bytes"
    assert _call(mcp, ctx, "whatsapp_request_history", chat_jid=CHAT)["anchor_message_id"] == "M1"
    store.close()


def test_send_tool_wrappers(tmp_path, monkeypatch):
    cfg = WhatsAppConfig(
        data_dir=str(tmp_path / "data"),
        media_dir=str(tmp_path / "media"),
        allow_send=True,
        allowed_recipients=(CHAT,),
    )
    media_dir = Path(cfg.media_dir)
    media_dir.mkdir()
    (media_dir / "a.png").write_bytes(b"png")
    (media_dir / "note.wav").write_bytes(b"wav")
    monkeypatch.setattr(audio, "convert_to_opus_ogg", lambda src, dst: Path(dst).write_bytes(b"ogg"))
    store = Store(cfg.data_dir)
    client = FakeClient()
    mcp = build_server(cfg, client_factory=lambda config, s: client)
    ctx = _ctx(cfg, store, client)
    assert _call(mcp, ctx, "whatsapp_send_message", recipient=PN, message="hi")["success"] is True
    assert _call(mcp, ctx, "whatsapp_send_file", recipient=PN, media_path="a.png")["media_type"] == "image"
    assert _call(mcp, ctx, "whatsapp_send_audio_message", recipient=PN, media_path="note.wav")["media_type"] == "audio"
    store.close()


if __name__ == "__main__":
    test_read_only_registers_no_send_tools()
    test_allow_send_registers_send_tools()
    test_message_content_is_flagged_untrusted()
    print("ok")
