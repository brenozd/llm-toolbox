from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from .registry import ServerSpec
from .types import JsonObject, JsonValue

REDACTED = "***"
SECRET_PARTS = ("password", "token", "secret")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class ResolvedConfig:
    path: str | None
    exists: bool
    valid: bool
    error: str | None
    redacted: JsonObject | None


def config_path(spec: ServerSpec) -> str | None:
    if spec.config_env:
        value = os.environ.get(spec.config_env)
        if value:
            return value
    return spec.config_default


def _is_secret(key: str) -> bool:
    lower = key.lower()
    return any(part in lower for part in SECRET_PARTS)


def redact(value: JsonValue) -> JsonValue:
    if isinstance(value, dict):
        return {str(k): (REDACTED if _is_secret(str(k)) else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def load(spec: ServerSpec, path: str | Path | None = None) -> JsonObject:
    target = str(path) if path is not None else config_path(spec)
    if not target:
        msg = f"{spec.name} has no config file; it is configured by environment"
        raise ConfigError(msg)
    config_file = Path(target)
    if not config_file.is_file():
        msg = f"config file not found at {config_file}"
        raise ConfigError(msg)
    try:
        raw = json.loads(config_file.read_text())
    except json.JSONDecodeError as e:
        msg = f"config file at {config_file} is not valid JSON: {e}"
        raise ConfigError(msg) from e
    if not isinstance(raw, dict):
        msg = "config must be a JSON object"
        raise ConfigError(msg)
    missing = [f for f in spec.config_required if not raw.get(f)]
    if missing:
        msg = f"config missing required field(s): {', '.join(missing)}"
        raise ConfigError(msg)
    return raw


def resolve(spec: ServerSpec, path: str | Path | None = None) -> ResolvedConfig:
    target = str(path) if path is not None else config_path(spec)
    if not target:
        return ResolvedConfig(path=None, exists=False, valid=True, error=None, redacted={})
    exists = Path(target).is_file()
    try:
        raw = load(spec, target)
    except ConfigError as e:
        return ResolvedConfig(path=target, exists=exists, valid=False, error=str(e), redacted=None)
    return ResolvedConfig(path=target, exists=exists, valid=True, error=None, redacted=redact(raw))
