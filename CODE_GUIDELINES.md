# CODE_GUIDELINES

Code rules for llm-toolbox.

## Tooling (pinned)
- Python `>=3.14` and `hatchling`; the project is a `src/` layout package (`src/llm_toolbox/`).
- `uv` is the default runner (`uv sync`, then `uv run ...`); every command also exists in the
  `hatch` `dev` environment (`hatch run dev:lint`, `dev:fmt`, `dev:typecheck`, `dev:test`, `dev:unit`,
  `dev:integration`) for machines that already use hatch.
- `ruff` for lint and format, config in `ruff.toml` (`select = ["ALL"]`, annotation rules `ANN`
  enabled, line length 120).
- `mypy` strict (`[tool.mypy] strict = true`, `packages = ["llm_toolbox"]`, `mypy_path = "src"`),
  config in `pyproject.toml`.
- `pytest` + `pytest-asyncio` (`asyncio_mode = "auto"`), tests under `tests/`; markers `live`
  (hits a real external service, skipped by default) and `integration` (spawns subprocesses/stdio
  MCP servers or uses local fake upstreams).
- `pre-commit` with commitizen (Conventional Commits), codespell, gitleaks, ruff-check/ruff-format
  and a local mypy hook (`uv run mypy`).
- Coverage gate lives in `[tool.coverage.report] fail_under`, set to the highest passing multiple of 5.

## Python
- Python 3.14 (`>=3.14` in `pyproject.toml`). Do not raise the floor without verifying the
  optional extras (`whatsapp`/`neonize`, `audio`/`transcribe-cpp`, `media`/`playwright`) on it.
- Strong typing: every function, method and attribute is annotated; no `Any` without a justified
  comment. JSON-RPC and HTTP payloads cross the wire through the documented `JsonValue`/`JsonObject`
  aliases in `src/llm_toolbox/types.py` and are narrowed field by field. No untyped `dict` payloads
  across module boundaries: use frozen dataclasses (or `TypedDict`/pydantic where a schema exists).
- Use `Literal`/`enum` for closed sets and `NewType` for ids when a value has an identity.
- Data crossing a layer boundary is immutable (`frozen=True`).
- Naming: `snake_case` for functions and modules, `PascalCase` for classes, `UPPER_CASE` for constants.
- No bare `except:` and no `except Exception` that swallows errors; the CLI boundary is the one
  documented place that reports and fails (`# noqa: BLE001`).
- Secrets and configuration come from config files (mounted read-only) or environment variables,
  never from code, and are never printed: `llm_toolbox.config.redact` masks keys containing
  `password`, `token` or `secret`. `llm-toolbox config <name>` prints the redacted view.
- Subprocess calls use fixed argv lists, never a shell; `lazy.py` documents its deliberate `S603`/`S607`
  suppressions where it runs the configured server command.

## Structure (target)
```
pyproject.toml        package metadata, dev environment, mypy, pytest and coverage config
ruff.toml             ruff config (select = ["ALL"])
src/llm_toolbox/
  __init__.py         __version__ source for hatch
  cli.py              llm-toolbox entry point: mcp list/start, config, doctor, login
  config.py           resolution, validation and redaction of server config files
  registry.py         the seven server specs (name, module, extra, env, config contract)
  lazy.py             stdio lazy MCP shim: cached metadata, spawn on first use, idle stop
  types.py            JSON wire-boundary aliases
  mcp/start.py        stdio server and lazy entry points
  servers/
    woodpecker/       client.py, config.py, server.py (FastMCP tools), tools.py
    vikunja/          client.py, config.py, server.py (FastMCP tools), tools.py
tests/
  unit/<area>/        pure tests: cli, core config, registry, lazy, mcp start, servers/*
  integration/        subprocess stdio MCP handshakes, CLI subprocesses, lazy end-to-end
docs/servers/         per-server documentation and example configs
scripts/              repo tooling (release.py, check-release.py, validate-plugin.py)
.woodpecker/          ci.yml (lint/typecheck/test/build) and build.yaml (per-server images)
.dev/                 plans, reports, notes (gitignored)
```
Layering: `registry` imports nothing from `servers` (proven by a test); `servers` import
`client`/`config`/`tools`/`server`; `cli` and `mcp.start` are the only callers of `lazy.Shim`.
Server modules are imported only when that server is started (or probed), never at CLI startup.

## Servers
- Each server is a FastMCP stdio server with `lifespan` opening its HTTP client and `serve()`
  calling `mcp.run()`.
- Tool functions in `server.py` are thin wrappers whose signatures are the public MCP schema;
  behaviour lives in `tools.py` (pure functions over the client) and HTTP details in `client.py`.
- Config is a frozen dataclass loaded from the server's config env var / `/config/config.json`;
  missing required fields fail with a clear `ConfigError` before any client is opened.
- Writes stay narrow and explicit; no delete endpoints are exposed.
- Third-party data returned by the upstream (task titles, comments, secrets) is untrusted: tool
  descriptions carry the warning where applicable.

## Tests
- Unit tests are pure (no network, no real services) and live under `tests/unit/<area>/`.
- Integration tests are marked `integration` and live under `tests/integration/`: stdio MCP
  `initialize` + `tools/list` + `tools/call` against a local fake HTTP upstream, CLI subprocess
  tests for `mcp list`/`config`/`doctor`, and the lazy shim end-to-end with a fake child.
- Any test that hits the network or a real external service must be marked `live` and is skipped by
  default.
- New non-trivial logic gets a test; coverage is enforced through `fail_under`.
