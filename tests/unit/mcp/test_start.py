from __future__ import annotations

import sys

from llm_toolbox import registry
from llm_toolbox.mcp import start


class FakeShim:
    instances = []

    def __init__(self, name, argv):
        self.name = name
        self.argv = argv
        self.refreshed = False
        self.served = False
        FakeShim.instances.append(self)

    def refresh(self):
        self.refreshed = True
        return 7

    def serve(self):
        self.served = True

    def shutdown(self, code=0):
        self.code = code


def test_default_child_uses_module_entry_point():
    assert start.default_child("woodpecker") == [sys.executable, "-m", "llm_toolbox", "mcp", "start", "woodpecker"]


def test_run_server_calls_module_serve(monkeypatch):
    called = []

    class FakeModule:
        @staticmethod
        def serve():
            called.append(True)

    monkeypatch.setattr(start.importlib, "import_module", lambda name: FakeModule)
    assert start.run_server(registry.get("woodpecker")) == 0
    assert called == [True]


def test_run_lazy_refresh_uses_child_argv(monkeypatch):
    FakeShim.instances.clear()
    monkeypatch.setattr(start, "Shim", FakeShim)
    monkeypatch.delenv("LAZY_MCP_IDLE_SECONDS", raising=False)
    spec = registry.get("woodpecker")
    assert start.run_lazy(spec, refresh=True, child=["echo", "hi"]) == 7
    shim = FakeShim.instances[-1]
    assert shim.refreshed is True
    assert shim.argv == ["echo", "hi"]
    assert shim.name == "woodpecker"


def test_run_lazy_defaults_to_own_child_and_sets_idle(monkeypatch):
    FakeShim.instances.clear()
    monkeypatch.setattr(start, "Shim", FakeShim)
    monkeypatch.setenv("LAZY_MCP_IDLE_SECONDS", "120")
    spec = registry.get("vikunja")
    assert start.run_lazy(spec) == 0
    shim = FakeShim.instances[-1]
    assert shim.served is True
    assert shim.argv == start.default_child("vikunja")


def test_run_lazy_sets_spec_idle_when_env_missing(monkeypatch):
    FakeShim.instances.clear()
    monkeypatch.setattr(start, "Shim", FakeShim)
    monkeypatch.delenv("LAZY_MCP_IDLE_SECONDS", raising=False)
    start.run_lazy(registry.get("woodpecker"))
    import os

    assert os.environ["LAZY_MCP_IDLE_SECONDS"] == "600.0"
