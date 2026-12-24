from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from ...types import JsonObject, JsonValue

DEFAULT_CONFIG_PATH = "/config/config.json"
DEFAULT_DATA_DIR = "/data"

REQUIRED_FIELDS = ("server_url", "password", "file")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class ActualConfig:
    server_url: str
    password: str = field(repr=False)
    file: str
    encryption_password: str | None = field(default=None, repr=False)
    data_dir: str = DEFAULT_DATA_DIR
    cert: bool | str = True

    @classmethod
    def from_dict(cls, raw: JsonObject) -> ActualConfig:
        missing = [f for f in REQUIRED_FIELDS if not raw.get(f)]
        if missing:
            msg = f"config missing required field(s): {', '.join(missing)}"
            raise ConfigError(msg)
        encryption_password = raw.get("encryption_password")
        cert = raw.get("cert", True)
        return cls(
            server_url=str(raw["server_url"]),
            password=str(raw["password"]),
            file=str(raw["file"]),
            encryption_password=str(encryption_password) if encryption_password is not None else None,
            data_dir=str(raw.get("data_dir", DEFAULT_DATA_DIR)),
            cert=cert if isinstance(cert, bool | str) else True,
        )


def load_config(path: str | Path | None = None) -> ActualConfig:
    config_path = Path(path or os.environ.get("ACTUAL_MCP_CONFIG", DEFAULT_CONFIG_PATH))
    if not config_path.is_file():
        msg = f"config file not found at {config_path}"
        raise ConfigError(msg)
    try:
        raw: JsonValue = json.loads(config_path.read_text())
    except json.JSONDecodeError as e:
        msg = f"config file at {config_path} is not valid JSON: {e}"
        raise ConfigError(msg) from e
    if not isinstance(raw, dict):
        msg = "config must be a JSON object"
        raise ConfigError(msg)
    return ActualConfig.from_dict(raw)
