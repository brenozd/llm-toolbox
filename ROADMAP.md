# ROADMAP

## Done
- Monorepo baseline (skills, extensions, per-server MCP servers).
- Wave Q: package scaffold under `src/llm_toolbox/` (CLI, registry, config, lazy shim), quality
  baseline (ruff `ALL`, mypy strict, pytest markers/coverage, pre-commit, CI gates), `woodpecker`
  and `vikunja` migrated with unit and integration tests, docs under `docs/servers/`.
- All seven servers migrated into `src/llm_toolbox/servers/` with their tests and docs under
  `tests/` and `docs/servers/`; one `docker/Dockerfile` builds the `slim`, `whatsapp`, `audio` and
  `media` profile targets.

## Next
- Publish `harbor.bzd.gg/bzd/llm-toolbox:slim|whatsapp|audio|media` from CI and enable the Forgejo PyPI registry
  (`uv publish`); verify `uv tool`/`uvx`/`pipx` installs from git and from the index.
- Run the measurement pass: image sizes are recorded (`slim` 304 MB, `whatsapp` 355 MB, `audio`
  400 MB, `media` 1.39 GB); idle RSS per server and the host shim's RSS are in `docs/MEASUREMENTS.md`.
- Build and publish the four targets for arm64; `neonize` runtime and `transcribe-cpp` aarch64
  wheels are untested.
- Refresh the `docs/servers/*.md` Run/Image snippets that still show the old per-server images
  and example-config filenames.

## Later
- Optional `llm-toolbox serve` unit (streamable HTTP endpoint, auth, status page).
- Live smoke tests marked `live` (skipped by default) against real Woodpecker/Vikunja instances.
- Evaluate the default OCR engine (tesseract) and the optional `rapidocr` extra on the package
  images; keep `av>=19,<20` and Python `>=3.14` constraints.
