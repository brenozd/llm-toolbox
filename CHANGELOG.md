# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
