from __future__ import annotations

import subprocess
import sys

import pytest

from llm_toolbox import __version__, registry

EXPECTED_NAMES = {
    "actual-budget", "woodpecker", "vikunja", "whatsapp",
    "audio-transcribe", "document-ocr", "storyboard-video",
}
EXPECTED_MODULES = {
    "actual-budget": "llm_toolbox.servers.actual_budget",
    "woodpecker": "llm_toolbox.servers.woodpecker",
    "vikunja": "llm_toolbox.servers.vikunja",
    "whatsapp": "llm_toolbox.servers.whatsapp",
    "audio-transcribe": "llm_toolbox.servers.audio_transcribe",
    "document-ocr": "llm_toolbox.servers.document_ocr",
    "storyboard-video": "llm_toolbox.servers.storyboard_video",
}
EXPECTED_EXTRAS = {
    "actual-budget": "actual",
    "woodpecker": "woodpecker",
    "vikunja": "vikunja",
    "whatsapp": "whatsapp",
    "audio-transcribe": "audio",
    "document-ocr": "ocr",
    "storyboard-video": "media",
}


def test_all_seven_servers_registered():
    assert {spec.name for spec in registry.SERVERS} == EXPECTED_NAMES
    assert set(registry.BY_NAME) == EXPECTED_NAMES
    assert __version__ == "2.9.0"


@pytest.mark.parametrize("name", sorted(EXPECTED_NAMES))
def test_server_spec_fields(name):
    spec = registry.get(name)
    assert spec.module == EXPECTED_MODULES[name]
    assert spec.extra == EXPECTED_EXTRAS[name]
    assert isinstance(spec.config_required, tuple)
    assert isinstance(spec.env_defaults, dict)
    assert isinstance(spec.system_bins, tuple)


def test_config_contracts():
    woodpecker = registry.get("woodpecker")
    assert (woodpecker.config_env, woodpecker.config_default) == (
        "WOODPECKER_MCP_CONFIG", "/config/config.json")
    assert woodpecker.config_required == ("base_url", "token")
    vikunja = registry.get("vikunja")
    assert (vikunja.config_env, vikunja.config_default) == (
        "VIKUNJA_MCP_CONFIG", "/config/config.json")
    assert vikunja.config_required == ("base_url", "token")
    actual = registry.get("actual-budget")
    assert (actual.config_env, actual.config_default) == (
        "ACTUAL_MCP_CONFIG", "/config/config.json")
    assert actual.config_required == ("server_url", "password", "file")
    whatsapp = registry.get("whatsapp")
    assert (whatsapp.config_env, whatsapp.config_default) == (
        "WHATSAPP_MCP_CONFIG", "/config/config.json")


def test_whatsapp_never_idle_stops():
    assert registry.get("whatsapp").lazy_idle_seconds == 0
    for spec in registry.SERVERS:
        if spec.name != "whatsapp":
            assert spec.lazy_idle_seconds == 600.0


def test_env_defaults_match_servers():
    audio = registry.get("audio-transcribe").env_defaults
    assert audio == {
        "ASR_MODEL_REPO": "handy-computer/parakeet-tdt-0.6b-v3-gguf",
        "ASR_MODEL_FILE": "parakeet-tdt-0.6b-v3-Q8_0.gguf",
    }
    ocr = registry.get("document-ocr").env_defaults
    assert ocr["DOCUMENT_OCR_ROOTS"] == "/data"
    assert ocr["DOCUMENT_OCR_MAX_MB"] == "50"
    assert ocr["DOCUMENT_OCR_MAX_PAGES"] == "20"
    assert ocr["DOCUMENT_OCR_TIMEOUT_S"] == "60"
    assert ocr["DOCUMENT_OCR_DPI"] == "200"
    assert ocr["DOCUMENT_OCR_WORKERS"].isdigit()
    board = registry.get("storyboard-video").env_defaults
    assert board == {
        "STORYBOARD_WORK": "/work",
        "STORYBOARD_REPO": "/repo",
        "STORYBOARD_MUSIC_DIR": "/music",
        "STORYBOARD_SFX_DIR": "/sfx",
        "STORYBOARD_TTS_BIN": "/opt/pocket-tts/pocket-tts",
        "STORYBOARD_TTS_HOME": "/opt/hf",
    }


def test_registry_does_not_import_server_modules():
    code = (
        "import sys, llm_toolbox.registry; "
        "bad = [m for m in sys.modules if m.startswith('llm_toolbox.servers.') "
        "or m in ('mcp', 'httpx')]; "
        "assert not bad, bad"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_unknown_server_raises_key_error():
    with pytest.raises(KeyError):
        registry.get("nope")
