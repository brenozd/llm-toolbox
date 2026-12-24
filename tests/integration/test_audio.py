from __future__ import annotations

import subprocess
import sys

import pytest

pytestmark = pytest.mark.integration

AUDIO_TRANSCRIBE_TOOLS = {"transcribe"}


def _by_id(responses):
    return {msg["id"]: msg for msg in responses if "id" in msg}


def test_audio_transcribe_stdio_initialize_and_tools_list(stdio_session):
    # HF_HUB_OFFLINE keeps the server from reaching the network even if a code path tried to.
    responses, proc = stdio_session("audio-transcribe", {"HF_HUB_OFFLINE": "1"})
    assert proc.returncode == 0, proc.stderr
    msgs = _by_id(responses)
    assert msgs[1]["result"]["serverInfo"]["name"] == "audio-transcribe"
    assert {t["name"] for t in msgs[2]["result"]["tools"]} == AUDIO_TRANSCRIBE_TOOLS


def test_server_module_import_does_not_load_heavy_deps():
    code = (
        "import sys; import llm_toolbox.servers.audio_transcribe.server; "
        "import llm_toolbox.servers.audio_transcribe.tools; "
        "print(*(name in sys.modules for name in "
        "('transcribe_cpp', 'huggingface_hub', 'av', 'numpy')))"
    )
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr
    assert res.stdout.split() == ["False", "False", "False", "False"], res.stdout
