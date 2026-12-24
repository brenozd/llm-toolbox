from __future__ import annotations

import asyncio
from types import SimpleNamespace

from llm_toolbox.servers.document_ocr import server, tools as t
from llm_toolbox.servers.document_ocr.config import Config
from llm_toolbox.servers.document_ocr.server import mcp

EXPECTED_TOOLS = {"ocr_document"}


def test_tools_registered():
    tools = asyncio.run(mcp.list_tools())
    assert {tool.name for tool in tools} == EXPECTED_TOOLS


def test_ocr_document_wrapper_delegates(monkeypatch):
    seen = {}

    def fake_ocr_document(config, path, pages, lang, mode):
        seen["config"] = config
        seen["args"] = (path, pages, lang, mode)
        return {"pages": []}

    monkeypatch.setattr(server, "load_config", Config)
    monkeypatch.setattr(t, "ocr_document", fake_ocr_document)
    result = server.ocr_document("a.pdf", pages="1", lang="eng", mode="ocr")
    assert result == {"pages": []}
    assert isinstance(seen["config"], Config)
    assert seen["args"] == ("a.pdf", "1", "eng", "ocr")


def test_serve_runs_stdio_server(monkeypatch):
    called = []
    monkeypatch.setattr(server, "mcp", SimpleNamespace(run=lambda: called.append(True)))
    server.serve()
    assert called == [True]
