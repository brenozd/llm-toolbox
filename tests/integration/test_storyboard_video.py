from __future__ import annotations

import subprocess
import sys

import pytest

pytestmark = pytest.mark.integration

# The old standalone storyboard-video-mcp server listed exactly these tools; mcp start must keep parity.
STORYBOARD_VIDEO_TOOLS = {
    "preflight",
    "scan_repo",
    "brand_tokens",
    "extract_code",
    "capture_web",
    "capture_terminal",
    "capture_terminal_session",
    "capture_gui",
    "validate_spec",
    "reframe",
    "suggest_voices",
    "narrate",
    "animatic",
    "shot_list",
    "stills",
    "get_spec_schema",
    "patch_spec",
    "audit_layout",
    "render",
    "render_status",
    "verify",
    "cutdown",
    "deliver",
    "round_log",
}


def _by_id(responses):
    return {msg["id"]: msg for msg in responses if "id" in msg}


def test_storyboard_video_stdio_initialize_and_tools_list(stdio_session):
    responses, proc = stdio_session("storyboard-video")
    assert proc.returncode == 0, proc.stderr
    msgs = _by_id(responses)
    assert msgs[1]["result"]["serverInfo"]["name"] == "storyboard-video"
    assert {t["name"] for t in msgs[2]["result"]["tools"]} == STORYBOARD_VIDEO_TOOLS


def test_server_module_import_does_not_load_heavy_deps():
    code = (
        "import sys; import llm_toolbox.servers.storyboard_video.server; "
        "print(*(name in sys.modules for name in ('playwright', 'numpy', 'av')))"
    )
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr
    assert res.stdout.split() == ["False", "False", "False"], res.stdout
