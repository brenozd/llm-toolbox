"""
neonize (whatsmeow Go core via ctypes) wrapper.

Event handlers are plain functions over proto events so they can be tested without a connection.
Everything the tools need is behind the small `WhatsAppClient` interface, which the tests fake.
"""

from __future__ import annotations

import contextlib
import mimetypes
import os
import threading
from collections.abc import Callable
from pathlib import Path

from neonize.client import NewClient
from neonize.events import (
    ConnectedEv,
    DisconnectedEv,
    HistorySyncEv,
    LoggedOutEv,
    MessageEv,
    PairStatusEv,
)
from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import Message
from neonize.utils.jid import Jid2String, build_jid

from ...types import JsonValue
from .jid import norm, split
from .protocol import SendResult
from .store import SESSION_DB, Store, iso_utc

UUID = b"whatsapp-mcp"
_MEDIA = (
    ("imageMessage", "image"),
    ("videoMessage", "video"),
    ("audioMessage", "audio"),
    ("documentMessage", "document"),
    ("stickerMessage", "sticker"),
)


def log(msg: str) -> None:
    """Stderr only: stdout belongs to the MCP transport."""


def jid_str(j: JsonValue) -> str:
    """Non-AD `user@server` string of a proto JID."""
    return str(Jid2String(j)) if getattr(j, "User", None) else str(getattr(j, "Server", "") or "")


def unix_seconds(ts: int) -> int:
    """Whatsmeow timestamps are unix milliseconds."""
    return ts // 1000 if ts > 10**11 else ts


def media_of(m: JsonValue) -> tuple[str, JsonValue] | None:
    """(kind, sub-message) for the media carried by a message, if any."""
    for field, kind in _MEDIA:
        if m.HasField(field):
            return kind, getattr(m, field)
    return None


_WRAPPERS = ("ephemeralMessage", "viewOnceMessage", "viewOnceMessageV2", "documentWithCaptionMessage")


def unwrap(m: JsonValue) -> JsonValue:
    """Peel disappearing/view-once/caption wrappers; their payload is the real message."""
    for _ in range(4):
        w = next((f for f in _WRAPPERS if m.HasField(f) and getattr(m, f).HasField("message")), None)
        if w is None:
            break
        m = getattr(m, w).message
    return m


def extract(m: JsonValue) -> tuple[str, str | None, str | None, int | None, bytes | None]:
    """waE2E message -> (content, media_type, filename, file_length, raw media sub-message)."""
    m = unwrap(m)
    if m.conversation:
        return str(m.conversation), None, None, None, None
    if m.HasField("extendedTextMessage"):
        return str(m.extendedTextMessage.text), None, None, None, None
    found = media_of(m)
    if not found:
        return "", None, None, None, None
    kind, sub = found
    mime = (sub.mimetype or "").split(";")[0].strip()
    ext = mimetypes.guess_extension(mime) if mime else None
    if kind == "audio" and mime in ("audio/ogg", "audio/opus"):
        ext = ".ogg"
    filename = getattr(sub, "fileName", "") or f"{kind}{ext or ''}"
    # keep only the media sub-message: that is all download_any needs
    raw = bytes(type(m)(**{kind + "Message": sub}).SerializeToString())
    length: int | None = sub.fileLength
    caption = str(getattr(sub, "caption", "") or "")
    return caption, kind, filename, length, raw


def _store(
    store: Store,
    *,
    mid: str,
    chat: str,
    sender: str,
    ts: int,
    from_me: bool,
    m: JsonValue,
    chat_name: str | None = None,
) -> None:
    if not mid or not chat:
        return
    content, kind, filename, length, raw = extract(m)
    if not (content or kind):
        return
    store.add_message(
        id=mid,
        chat_jid=chat,
        sender=sender,
        content=content,
        timestamp=iso_utc(unix_seconds(ts)),
        is_from_me=from_me,
        chat_name=chat_name,
        media_type=kind,
        filename=filename,
        file_length=length,
        raw=raw,
    )


def on_message(store: Store, ev: JsonValue, own_jid: str | None = None) -> None:
    src = ev.Info.MessageSource
    chat = norm(jid_str(src.Chat))
    sender = norm(jid_str(src.Sender))
    if not sender:
        sender = (own_jid or "me") if src.IsFromMe else chat
    # a DM's push name is the other party's; our own messages carry ours
    name = ev.Info.Pushname if ev.Info.Pushname and not src.IsFromMe and not src.IsGroup else None
    _store(
        store,
        mid=ev.Info.ID,
        chat=chat,
        sender=sender,
        ts=ev.Info.Timestamp,
        from_me=src.IsFromMe,
        m=ev.Message,
        chat_name=name,
    )


def on_history(store: Store, ev: JsonValue, own_jid: str | None = None) -> None:
    for conv in ev.Data.conversations:
        chat = norm(conv.ID)
        if not chat:
            continue
        store.upsert_chat(chat, conv.name or conv.displayName or None, None)
        for hm in conv.messages:
            wm = hm.message
            participant = wm.key.participant or wm.participant
            sender = norm(participant) if participant else (own_jid or "me") if wm.key.fromMe else chat
            _store(
                store,
                mid=wm.key.ID,
                chat=chat,
                sender=sender,
                ts=wm.messageTimestamp,
                from_me=wm.key.fromMe,
                m=wm.message,
            )


class NeonizeClient:
    """The real client: one process, Go core loaded in-process, connect runs in a thread."""

    def __init__(
        self,
        data_dir: str | Path,
        store: Store | None = None,
        qr: Callable[[bytes], None] | None = None,
    ) -> None:
        self.store = store
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.session_path = self.data_dir / SESSION_DB
        os.close(os.open(self.session_path, os.O_CREAT | os.O_RDWR, 0o600))
        self.data_dir.chmod(0o700)
        self.session_path.chmod(0o600)
        self._nc: JsonValue = NewClient(str(self.session_path), uuid=UUID.decode())
        self.connected = threading.Event()
        self.paired = threading.Event()
        self._thread: threading.Thread | None = None
        # serve must never print the pairing QR into the log stream
        qr_cb: Callable[[bytes], None] = qr or (lambda _data: log("not paired: run `llm-toolbox login whatsapp`"))

        def on_qr(_client: JsonValue, data: bytes) -> None:
            qr_cb(data)

        self._nc.event.qr(on_qr)
        self._register()

    # -- handlers
    def _register(self) -> None:
        def guard(fn: Callable[[JsonValue], None], name: str) -> Callable[[JsonValue, JsonValue], None]:
            def run(_client: JsonValue, ev: JsonValue) -> None:
                try:
                    fn(ev)
                except Exception as exc:  # noqa: BLE001 - a handler error must not escape into the Go callback thread
                    log(f"{name} handler failed: {type(exc).__name__}")

            return run

        def store_call(fn: Callable[[Store, JsonValue], None]) -> Callable[[JsonValue], None]:
            def run(ev: JsonValue) -> None:
                if self.store is not None:
                    fn(self.store, ev)

            return run

        def on_connected(_ev: JsonValue) -> None:
            self.connected.set()
            log("connected")

        def on_pair(_ev: JsonValue) -> None:
            self.paired.set()
            log("paired")

        def on_logout(_ev: JsonValue) -> None:
            log("logged out; run `llm-toolbox login whatsapp` again")

        def on_disconnected(_ev: JsonValue) -> None:
            self.connected.clear()
            log("disconnected")

        reg = self._nc.event
        reg(MessageEv)(guard(store_call(lambda s, e: on_message(s, e, self.own_jid())), "message"))
        reg(HistorySyncEv)(guard(store_call(lambda s, e: on_history(s, e, self.own_jid())), "history"))
        reg(ConnectedEv)(guard(on_connected, "connected"))
        reg(PairStatusEv)(guard(on_pair, "pair"))
        reg(LoggedOutEv)(guard(on_logout, "logout"))
        reg(DisconnectedEv)(guard(on_disconnected, "disconnected"))

    # -- lifecycle
    def connect(self) -> None:
        """Start connecting in the background: neonize's connect() blocks until stopped."""
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="neonize", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            self._nc.connect()
        except Exception as exc:  # noqa: BLE001 - a failed connection must be reported, not crash the thread
            log(f"connection error: {type(exc).__name__}: {exc}")
        finally:
            self.connected.clear()

    def wait_connected(self, timeout: float) -> bool:
        return self.connected.wait(timeout)

    def close(self) -> None:
        with contextlib.suppress(Exception):
            self._nc.stop()
        if self._thread is not None:
            self._thread.join(5)
            self._thread = None

    # -- state
    @property
    def is_connected(self) -> bool:
        try:
            return bool(self._nc.is_connected)
        except Exception:  # noqa: BLE001 - a Go core call can fail after logout
            return False

    @property
    def is_logged_in(self) -> bool:
        try:
            return bool(self._nc.is_logged_in)
        except Exception:  # noqa: BLE001 - a Go core call can fail after logout
            return False

    def own_jid(self) -> str | None:
        me = getattr(self._nc, "me", None)
        jid = getattr(me, "JID", None) if me is not None else None
        return norm(jid_str(jid)) if jid is not None else None

    # -- actions
    @staticmethod
    def _to(jid: str) -> JsonValue:
        user, server = split(jid)
        return build_jid(user, server)

    def send_text(self, jid: str, text: str) -> SendResult:
        return {"message_id": str(self._nc.send_message(self._to(jid), text).ID)}

    def send_file(self, jid: str, data: bytes, kind: str, filename: str) -> SendResult:
        """Send media of the given kind: image | video | document | audio | voice (ogg/opus voice note)."""
        to = self._to(jid)
        if kind == "image":
            resp = self._nc.send_image(to, data)
        elif kind == "video":
            resp = self._nc.send_video(to, data)
        elif kind in ("audio", "voice"):
            resp = self._nc.send_audio(to, data, ptt=kind == "voice")
        else:
            resp = self._nc.send_document(to, data, filename=filename)
        return {"message_id": str(resp.ID)}

    def request_history(self, chat_jid: str, message_id: str, from_me: bool, timestamp: int, count: int) -> None:
        self._nc.request_history_sync(self._to(chat_jid), message_id, from_me, timestamp, count)

    def download(self, raw: bytes) -> bytes:
        data = self._nc.download_any(Message.FromString(raw))
        if data is None:
            msg = "the server returned no media for that message"
            raise RuntimeError(msg)
        return bytes(data)
