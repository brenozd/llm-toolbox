from __future__ import annotations

import pytest

from llm_toolbox.servers.whatsapp import cli
from llm_toolbox.servers.whatsapp.config import WhatsAppConfig


class FakeClient:
    def __init__(self, data_dir, store=None, qr=None):
        self.data_dir = data_dir
        self.store = store
        self.qr = qr
        self.connected = False
        self.closed = False
        self.paired = True

    def connect(self):
        self.connected = True
        if self.qr:
            self.qr(b"whatsapp-pairing-token")

    def wait_connected(self, timeout):
        return self.paired

    @property
    def is_logged_in(self):
        return self.paired

    def close(self):
        self.closed = True


def test_login_prints_qr_and_returns_zero(tmp_path, monkeypatch, capsys):
    created = {}

    def factory(data_dir, store=None, qr=None):
        client = FakeClient(data_dir, store, qr)
        created["client"] = client
        return client

    monkeypatch.setattr(cli, "NeonizeClient", factory)
    cfg = WhatsAppConfig(data_dir=str(tmp_path / "data"), media_dir=str(tmp_path))
    assert cli._login(cfg) == 0
    assert created["client"].connected and created["client"].closed
    assert capsys.readouterr().err.strip(), "the QR code must be drawn on stderr"


def test_login_timeout_returns_one(tmp_path, monkeypatch):
    class TimeoutClient(FakeClient):
        def __init__(self, data_dir, store=None, qr=None):
            super().__init__(data_dir, store, qr)
            self.paired = False

    monkeypatch.setattr(cli, "NeonizeClient", TimeoutClient)
    cfg = WhatsAppConfig(data_dir=str(tmp_path / "data"), media_dir=str(tmp_path))
    assert cli._login(cfg) == 1


def test_print_qr_writes_to_stderr(capsys):
    cli.print_qr(b"whatsapp-pairing-token")
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip()


def test_run_login_exits_with_the_login_code(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "_login", lambda config: 3)

    def fake_exit(code):
        raise SystemExit(code)

    monkeypatch.setattr(cli.os, "_exit", fake_exit)
    cfg = WhatsAppConfig(data_dir=str(tmp_path), media_dir=str(tmp_path))
    with pytest.raises(SystemExit) as exc:
        cli.run_login(cfg)
    assert exc.value.code == 3
