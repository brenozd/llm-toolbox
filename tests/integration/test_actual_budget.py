from __future__ import annotations

import os
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

ACTUAL_TOOLS = {
    "list_accounts",
    "list_categories",
    "list_transactions",
    "get_budget_amount",
    "create_new_transaction",
    "update_existing_transaction",
    "set_category_budget_amount",
    "mark_transaction_transfer",
    "create_payee_rule",
    "create_transfer_rule",
}

SITECUSTOMIZE = """\
from actual import Actual


def _init(self, **kwargs):
    self._in_context = False


def _enter(self):
    return self


def _exit(self, _exc_type, _exc, _tb):
    return None


Actual.__init__ = _init
Actual.__enter__ = _enter
Actual.__exit__ = _exit
"""


def test_actual_budget_stdio_initialize_and_tools_list(stdio_session, temp_config, tmp_path: Path):
    patch_dir = tmp_path / "stub"
    patch_dir.mkdir()
    (patch_dir / "sitecustomize.py").write_text(SITECUSTOMIZE)
    cfg = temp_config(
        {
            "server_url": "http://127.0.0.1:9",
            "password": "pw",
            "file": "budget",
            "data_dir": str(tmp_path / "data"),
        }
    )
    pythonpath = os.pathsep.join(filter(None, [str(patch_dir), os.environ.get("PYTHONPATH", "")]))
    responses, proc = stdio_session(
        "actual-budget",
        {"ACTUAL_MCP_CONFIG": str(cfg), "PYTHONPATH": pythonpath},
    )
    assert proc.returncode == 0, proc.stderr
    by_id = {msg["id"]: msg for msg in responses if "id" in msg}
    assert by_id[1]["result"]["serverInfo"]["name"] == "actual-budget"
    assert {tool["name"] for tool in by_id[2]["result"]["tools"]} == ACTUAL_TOOLS
