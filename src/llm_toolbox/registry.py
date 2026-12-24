from __future__ import annotations

import os
from dataclasses import dataclass, field

DEFAULT_LAZY_IDLE_SECONDS = 600.0


@dataclass(frozen=True)
class ServerSpec:
    name: str
    module: str
    extra: str
    config_env: str | None = None
    config_default: str | None = None
    config_required: tuple[str, ...] = ()
    env_defaults: dict[str, str] = field(default_factory=dict)
    lazy_idle_seconds: float = DEFAULT_LAZY_IDLE_SECONDS
    system_bins: tuple[str, ...] = ()


SERVERS: tuple[ServerSpec, ...] = (
    ServerSpec(
        name="actual-budget",
        module="llm_toolbox.servers.actual_budget",
        extra="actual",
        config_env="ACTUAL_MCP_CONFIG",
        config_default="/config/config.json",
        config_required=("server_url", "password", "file"),
    ),
    ServerSpec(
        name="woodpecker",
        module="llm_toolbox.servers.woodpecker",
        extra="woodpecker",
        config_env="WOODPECKER_MCP_CONFIG",
        config_default="/config/config.json",
        config_required=("base_url", "token"),
    ),
    ServerSpec(
        name="vikunja",
        module="llm_toolbox.servers.vikunja",
        extra="vikunja",
        config_env="VIKUNJA_MCP_CONFIG",
        config_default="/config/config.json",
        config_required=("base_url", "token"),
    ),
    ServerSpec(
        name="whatsapp",
        module="llm_toolbox.servers.whatsapp",
        extra="whatsapp",
        config_env="WHATSAPP_MCP_CONFIG",
        config_default="/config/config.json",
        lazy_idle_seconds=0.0,
    ),
    ServerSpec(
        name="audio-transcribe",
        module="llm_toolbox.servers.audio_transcribe",
        extra="audio",
        env_defaults={
            "ASR_MODEL_REPO": "handy-computer/parakeet-tdt-0.6b-v3-gguf",
            "ASR_MODEL_FILE": "parakeet-tdt-0.6b-v3-Q8_0.gguf",
        },
    ),
    ServerSpec(
        name="document-ocr",
        module="llm_toolbox.servers.document_ocr",
        extra="ocr",
        env_defaults={
            "DOCUMENT_OCR_ROOTS": "/data",
            "DOCUMENT_OCR_MAX_MB": "50",
            "DOCUMENT_OCR_MAX_PAGES": "20",
            "DOCUMENT_OCR_TIMEOUT_S": "60",
            "DOCUMENT_OCR_DPI": "200",
            "DOCUMENT_OCR_WORKERS": str(os.cpu_count() or 1),
        },
        system_bins=("tesseract",),
    ),
    ServerSpec(
        name="storyboard-video",
        module="llm_toolbox.servers.storyboard_video",
        extra="media",
        env_defaults={
            "STORYBOARD_WORK": "/work",
            "STORYBOARD_REPO": "/repo",
            "STORYBOARD_MUSIC_DIR": "/music",
            "STORYBOARD_SFX_DIR": "/sfx",
            "STORYBOARD_TTS_BIN": "/opt/pocket-tts/pocket-tts",
            "STORYBOARD_TTS_HOME": "/opt/hf",
        },
        system_bins=("ffmpeg", "ffprobe"),
    ),
)

BY_NAME: dict[str, ServerSpec] = {spec.name: spec for spec in SERVERS}


def get(name: str) -> ServerSpec:
    try:
        return BY_NAME[name]
    except KeyError:
        msg = f"unknown server: {name}"
        raise KeyError(msg) from None
