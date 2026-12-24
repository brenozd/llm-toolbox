from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from ...types import JsonObject

DEFAULT_CONFIG_PATH = "/config/config.json"

REQUIRED_FIELDS = ("base_url", "token")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class WoodpeckerConfig:
    base_url: str
    token: str = field(repr=False)

    @classmethod
    def from_dict(cls, raw: JsonObject) -> WoodpeckerConfig:
        missing = [f for f in REQUIRED_FIELDS if not raw.get(f)]
        if missing:
            msg = f"config missing required field(s): {', '.join(missing)}"
            raise ConfigError(msg)
        return cls(base_url=raw["base_url"].rstrip("/"), token=raw["token"])


def load_config(path: str | Path | None = None) -> WoodpeckerConfig:
    config_path = Path(path or os.environ.get("WOODPECKER_MCP_CONFIG", DEFAULT_CONFIG_PATH))
    if not config_path.is_file():
        msg = f"config file not found at {config_path}"
        raise ConfigError(msg)
    try:
        raw = json.loads(config_path.read_text())
    except json.JSONDecodeError as e:
        msg = f"config file at {config_path} is not valid JSON: {e}"
        raise ConfigError(msg) from e
    return WoodpeckerConfig.from_dict(raw)
