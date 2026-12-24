from __future__ import annotations

import pytest

from llm_toolbox.servers.audio_transcribe.config import DEFAULT_FILENAME, DEFAULT_REPO, load_config


def test_config_defaults(monkeypatch):
    monkeypatch.delenv("ASR_MODEL_REPO", raising=False)
    monkeypatch.delenv("ASR_MODEL_FILE", raising=False)
    config = load_config()
    assert config.repo == DEFAULT_REPO
    assert config.filename == DEFAULT_FILENAME


def test_config_env_overrides(monkeypatch):
    monkeypatch.setenv("ASR_MODEL_REPO", "org/repo")
    monkeypatch.setenv("ASR_MODEL_FILE", "model.gguf")
    assert load_config().repo == "org/repo"
    assert load_config().filename == "model.gguf"


def test_config_is_frozen():
    config = load_config()
    with pytest.raises(AttributeError):
        config.repo = "other"  # type: ignore[misc]
