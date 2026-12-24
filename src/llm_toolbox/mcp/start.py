from __future__ import annotations

import importlib
import os
import signal
import sys

from ..registry import ServerSpec


def default_child(name: str) -> list[str]:
    return [sys.executable, "-m", "llm_toolbox", "mcp", "start", name]


def run_server(spec: ServerSpec) -> int:
    module = importlib.import_module(f"{spec.module}.server")
    serve = getattr(module, "serve")
    serve()
    return 0


def run_lazy(spec: ServerSpec, refresh: bool = False, child: list[str] | None = None) -> int:
    from ..lazy import Shim

    if not os.environ.get("LAZY_MCP_IDLE_SECONDS"):
        os.environ["LAZY_MCP_IDLE_SECONDS"] = str(spec.lazy_idle_seconds)
    argv = list(child) if child else default_child(spec.name)
    shim = Shim(spec.name, argv)
    if refresh:
        return shim.refresh()
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *_: shim.shutdown(0))
    shim.serve()
    return 0
