from __future__ import annotations

import subprocess
import sys

import pytest

pytestmark = pytest.mark.integration


def test_registry_does_not_import_server_modules():
    code = (
        "import sys, llm_toolbox.registry; "
        "bad = [m for m in sys.modules if m.startswith('llm_toolbox.servers.') "
        "or m in ('mcp', 'httpx')]; "
        "assert not bad, bad"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0
