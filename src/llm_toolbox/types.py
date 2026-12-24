"""
Wire types shared across MCP and HTTP boundaries.

JSON-RPC messages and HTTP JSON responses are dynamic at the wire boundary;
parsers narrow each field before use. The aliases keep that dynamism in one
documented place instead of scattering bare ``Any`` annotations.
"""

from __future__ import annotations

from typing import Any

# One documented boundary alias: wire payloads are validated field by field.
JsonValue = Any
JsonObject = dict[str, Any]
