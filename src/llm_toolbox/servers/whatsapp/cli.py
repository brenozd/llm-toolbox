"""Pairing command: `llm-toolbox login whatsapp` (QR on stderr, session in the data dir)."""

from __future__ import annotations

import os
import sys

import segno

from .client import NeonizeClient, log
from .config import WhatsAppConfig, load_config
from .store import Store

__all__ = ["load_config", "print_qr", "run_login"]

LOGIN_TIMEOUT = 180.0


def print_qr(data: bytes) -> None:
    """Terminal QR: stderr, so a redirected stdout can never swallow the code."""
    segno.make_qr(data.decode()).terminal(compact=True, out=sys.stderr)


def _login(config: WhatsAppConfig) -> int:
    store = Store(config.data_dir)
    client = NeonizeClient(config.data_dir, store, qr=print_qr)
    try:
        client.connect()
        if client.wait_connected(LOGIN_TIMEOUT) or client.is_logged_in:
            log("paired; the session is stored in the data dir")
            return 0
        log(f"login timed out after {int(LOGIN_TIMEOUT)}s")
        return 1
    finally:
        client.close()
        store.close()


def run_login(config: WhatsAppConfig) -> int:
    """Run the QR login and exit the process: neonize's non-daemon worker would keep it alive."""
    rc = _login(config)
    sys.stderr.flush()
    os._exit(rc)
    return rc
