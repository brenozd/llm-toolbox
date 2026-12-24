from __future__ import annotations

import pytest

pytestmark = pytest.mark.integration

DOCUMENT_OCR_TOOLS = {"ocr_document"}


def test_document_ocr_stdio_initialize_and_tools_list(stdio_session):
    responses, proc = stdio_session("document-ocr")
    assert proc.returncode == 0, proc.stderr
    msgs = {msg["id"]: msg for msg in responses if "id" in msg}
    assert msgs[1]["result"]["serverInfo"]["name"] == "document-ocr"
    assert {tool["name"] for tool in msgs[2]["result"]["tools"]} == DOCUMENT_OCR_TOOLS
