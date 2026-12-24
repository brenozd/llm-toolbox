from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from .registry import ServerSpec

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
    redacted: dict | None


def config_path(spec: ServerSpec) -> str | None:
    if spec.config_env:
        value = os.environ.get(spec.config_env)
        if value:
            return value
    return spec.config_default


def _is_secret(key: str) -> bool:
    lower = key.lower()
    return any(part in lower for part in SECRET_PARTS)


def redact(value):
    if isinstance(value, dict):
        return {k: (REDACTED if _is_secret(str(k)) else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def load(spec: ServerSpec, path: str | Path | None = None) -> dict:
    target = str(path) if path is not None else config_path(spec)
    if not target:
        raise ConfigError(f"{spec.name} has no config file; it is configured by environment")
    config_file = Path(target)
    if not config_file.is_file():
        raise ConfigError(f"config file not found at {config_file}")
    try:
        raw = json.loads(config_file.read_text())
    except json.JSONDecodeError as e:
        raise ConfigError(f"config file at {config_file} is not valid JSON: {e}") from e
    if not isinstance(raw, dict):
        raise ConfigError("config must be a JSON object")
    missing = [f for f in spec.config_required if not raw.get(f)]
    if missing:
        raise ConfigError(f"config missing required field(s): {', '.join(missing)}")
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
    return ResolvedConfig(path=target, exists=exists, valid=True, error=None,
                          redacted=redact(raw))
