"""
Contract tests for the transcription extra: the engine pin and the model default.

Plain asserts (no fixtures), so they run both under pytest and with a bare
``python3 -c "[getattr(tc, n)() for n in dir(tc) if n.startswith('test_')]"``.
"""

from __future__ import annotations

import os
import re
import tomllib
from importlib import metadata
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parents[4] / "pyproject.toml"


def _deps() -> dict[str, str]:
    data = tomllib.loads(PYPROJECT.read_text())
    out = {}
    for spec in data["project"]["optional-dependencies"]["audio"]:
        name, version = re.match(r"([A-Za-z0-9_.-]+)\s*(.*)", spec).groups()
        out[name.lower()] = version
    return out


def _installed(pkg: str) -> tuple[int, ...] | None:
    try:
        raw = metadata.version(pkg)
    except metadata.PackageNotFoundError:
        return None
    return tuple(int(p) for p in re.findall(r"\d+", raw)[:3])


def test_native_engine_is_pinned() -> None:
    """transcribe-cpp is 0.x: its API may break between releases."""
    assert _deps()["transcribe-cpp"].startswith("==0.2."), _deps()["transcribe-cpp"]
    installed = _installed("transcribe-cpp")
    if installed is not None:
        assert installed[:2] == (0, 2), installed


def test_decisions_pins_held() -> None:
    deps = _deps()
    assert deps["huggingface_hub"] == ">=0.24,<2"
    assert deps["numpy"] == ">=1.26,<3"
    assert deps["av"] == ">=19,<20"


def test_default_model_is_parakeet_v3_and_overridable() -> None:
    from llm_toolbox.servers.audio_transcribe.config import load_config

    saved = os.environ.pop("ASR_MODEL_FILE", None)
    try:
        assert "parakeet-tdt-0.6b-v3" in load_config().filename
        os.environ["ASR_MODEL_FILE"] = "x.gguf"
        assert load_config().filename == "x.gguf"
    finally:
        os.environ.pop("ASR_MODEL_FILE", None)
        if saved is not None:
            os.environ["ASR_MODEL_FILE"] = saved
