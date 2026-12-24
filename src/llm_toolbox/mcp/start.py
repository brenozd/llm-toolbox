"""MCP subcommands: list servers and start them over stdio."""

from __future__ import annotations

import importlib
import os
import signal
import sys
from types import FrameType

from ..lazy import Shim
from ..registry import ServerSpec


def default_child(name: str) -> list[str]:
    return [sys.executable, "-m", "llm_toolbox", "mcp", "start", name]


def run_server(spec: ServerSpec) -> int:
    module = importlib.import_module(f"{spec.module}.server")
    module.serve()
    return 0


def run_lazy(spec: ServerSpec, *, refresh: bool = False, child: list[str] | None = None) -> int:
    if not os.environ.get("LAZY_MCP_IDLE_SECONDS"):
        os.environ["LAZY_MCP_IDLE_SECONDS"] = str(spec.lazy_idle_seconds)
    argv = list(child) if child else default_child(spec.name)
    shim = Shim(spec.name, argv)
    if refresh:
        return shim.refresh()

    def _on_signal(_signum: int, _frame: FrameType | None) -> None:
        shim.shutdown(0)

    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, _on_signal)
    shim.serve()
    return 0
