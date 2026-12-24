# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [3.0.3] - 2026-12-24

### Fixed
- `scripts/release.py` generates `pi-mcp.json` with `--user "$(id -u):$(id -g)"` for config-mounted
  servers (except whatsapp); 3.0.2 dropped it on regeneration, so 0600 configs were unreadable.

## [3.0.2] - 2026-12-24

### Fixed
- `pi-mcp.json`: actual-budget, woodpecker and vikunja run as the host user (`--user`), so 0600
  config files are readable by the non-root image user.

## [3.0.1] - 2026-12-24

### Fixed
- `woodpecker_server_info` no longer fails on the plain-text `/version` and `/healthz` responses.
- CI: explicit memory limits on the typecheck and test steps (Kubernetes backend OOM kills), and
  images are built only after the `ci` workflow passes.

## [3.0.0] - 2026-12-24

### Changed
- **Breaking:** the single heavy image is split into four buildx targets in
  `harbor.bzd.gg/bzd/llm-toolbox`: `slim` (vikunja, woodpecker, actual-budget, document-ocr,
  304 MB, was 633 MB), `whatsapp` (355 MB), `audio` (400 MB) and `media` (storyboard-video only,
  1.39 GB, was 1.89 GB). Servers that previously ran from `media` (whatsapp, audio-transcribe) must
  use the `whatsapp` and `audio` tags. `pi-mcp.json` and the Claude plugin already point to them.
- `llm-toolbox mcp start <name>` exits 1 with a clear message when the image lacks that
  server's extra; `mcp list` and `doctor` show `extra=<name>:yes|no`.
- Idle RSS per server is 51-90 MiB (see `docs/MEASUREMENTS.md`).

### Fixed
- CI: gates run with `uv run --no-sync` (no parallel `.venv` races), install `libmagic1` and
  `ffmpeg` for tests, and the sdist is whitelisted so CI workspace dirs are not packaged.

### Added
- Package scaffold under `src/llm_toolbox/` (`hatchling`, Python `>=3.14`, version sourced from
  `src/llm_toolbox/__init__.py`) with the `llm-toolbox` CLI entry point: `mcp list`,
  `mcp start`, `config`, `doctor` (including `--probe`) and `login`.
- Server registry with the seven server specs and their config/extras contracts; config resolution,
  validation and secret redaction (`llm-toolbox config` never prints tokens or passwords).
- Lazy stdio MCP shim (`llm_toolbox.lazy`): answers `initialize` and `*/list` from a per-entry cache,
  spawns the real server on first use, rewrites the cache when the tool list changes, and stops an
  idle child.
- Migrated `woodpecker` and `vikunja` servers into `src/llm_toolbox/servers/` with their FastMCP
  tool wrappers, HTTP clients, configs and per-server docs under `docs/servers/`.
- Quality baseline: `ruff.toml` (`select = ["ALL"]`), strict mypy (`packages = ["llm_toolbox"]`),
  pytest markers `integration`/`live`, coverage gate, `.editorconfig`, `.gitleaks.toml`,
  `.pre-commit-config.yaml` (ruff, mypy, codespell, gitleaks, commitizen) and `.woodpecker/ci.yml`
  (lint, typecheck, unit, integration, build).
- Tests reorganized into `tests/unit/<area>/` and `tests/integration/`, with new unit coverage for
  the CLI, config, registry, mcp start and lazy shim, and integration tests for stdio MCP
  handshakes/tool calls against a fake upstream, CLI subprocesses and the lazy shim end-to-end.

### Changed
- Tests moved from flat `tests/test_*.py` files to `tests/unit/` and `tests/integration/` with
  shared fixtures in `tests/conftest.py`.
- Webhook/CI image builds remain in `.woodpecker/build.yaml`; package gates live in
  `.woodpecker/ci.yml`.

## [2.9.0]

### Added
- Initial public version of the llm-toolbox repository with reusable agent skills, extensions and
  the per-server scripts before the package migration.
