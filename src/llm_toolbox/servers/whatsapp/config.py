from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...types import JsonValue
from .jid import canonical

DEFAULT_CONFIG_PATH = "/config/config.json"
DEFAULT_MAX_MEDIA_BYTES = 64 * 1024 * 1024


class ConfigError(ValueError):
    pass


def valid_recipient(value: str) -> bool:
    return canonical(value) is not None


def _str_field(raw: dict[str, Any], key: str, default: str) -> str:
    value = raw.get(key, default)
    if not isinstance(value, str) or not value:
        msg = f"{key} must be a non-empty string"
        raise ConfigError(msg)
    return value


def _opt_str_field(raw: dict[str, Any], key: str) -> str | None:
    if key not in raw:
        return None
    value = raw[key]
    if not isinstance(value, str) or not value:
        msg = f"{key} must be a non-empty string"
        raise ConfigError(msg)
    return value


def _recipients(raw: dict[str, Any]) -> tuple[str, ...]:
    value = raw.get("allowed_recipients", [])
    if not isinstance(value, list):
        msg = "allowed_recipients must be a list of strings"
        raise ConfigError(msg)
    out: list[str] = []
    bad: list[str] = []
    for item in value:
        if not isinstance(item, str):
            msg = "allowed_recipients must be a list of strings"
            raise ConfigError(msg)
        jid = canonical(item)
        if jid is None:
            bad.append(item)
        else:
            out.append(jid)
    if bad:
        msg = f"allowed_recipients has invalid entries (need 6-15 digits or a JID): {', '.join(bad)}"
        raise ConfigError(msg)
    return tuple(out)


@dataclass(frozen=True)
class WhatsAppConfig:
    data_dir: str = "/data"
    media_dir: str = "/media"
    allow_send: bool = False
    allowed_recipients: tuple[str, ...] = ()
    max_media_bytes: int = DEFAULT_MAX_MEDIA_BYTES
    downloads_dir: str | None = None

    @classmethod
    def from_dict(cls, raw: JsonValue) -> WhatsAppConfig:
        if not isinstance(raw, dict):
            msg = "config must be a JSON object"
            raise ConfigError(msg)
        unknown = sorted(set(raw) - set(cls.__dataclass_fields__))
        if unknown:
            msg = f"unknown config key(s): {', '.join(unknown)}"
            raise ConfigError(msg)
        allow_send = raw.get("allow_send", False)
        if not isinstance(allow_send, bool):
            msg = "allow_send must be a boolean"
            raise ConfigError(msg)
        max_media_bytes = raw.get("max_media_bytes", DEFAULT_MAX_MEDIA_BYTES)
        if isinstance(max_media_bytes, bool) or not isinstance(max_media_bytes, int) or max_media_bytes <= 0:
            msg = "max_media_bytes must be a positive integer"
            raise ConfigError(msg)
        # normalized so that the digits form and the JID form of a number compare equal
        return cls(
            data_dir=_str_field(raw, "data_dir", "/data"),
            media_dir=_str_field(raw, "media_dir", "/media"),
            allow_send=allow_send,
            allowed_recipients=_recipients(raw),
            max_media_bytes=max_media_bytes,
            downloads_dir=_opt_str_field(raw, "downloads_dir"),
        )


def load_config(path: str | Path | None = None) -> WhatsAppConfig:
    config_path = Path(path or os.environ.get("WHATSAPP_MCP_CONFIG", DEFAULT_CONFIG_PATH))
    if not config_path.is_file():
        msg = f"config file not found at {config_path}"
        raise ConfigError(msg)
    try:
        raw = json.loads(config_path.read_text())
    except json.JSONDecodeError as e:
        msg = f"config file at {config_path} is not valid JSON: {e}"
        raise ConfigError(msg) from e
    return WhatsAppConfig.from_dict(raw)
