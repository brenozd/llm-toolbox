# ROADMAP

## Done
- Monorepo baseline (skills, extensions, per-server scripts under `servers/`).
- Wave Q: package scaffold under `src/llm_toolbox/` (CLI, registry, config, lazy shim), quality
  baseline (ruff `ALL`, mypy strict, pytest markers/coverage, pre-commit, CI gates), `woodpecker`
  and `vikunja` migrated with unit and integration tests, docs under `docs/servers/`.

## Next
- Migrate `actual-budget`, `whatsapp`, `audio-transcribe`, `document-ocr` and `storyboard-video`
  into `src/llm_toolbox/servers/`, porting their tests to `tests/unit/<server>/` and
  `tests/integration/`.
- Add integration probes with fake upstreams for each migrated server and extend coverage for the
  optional extras (`actual`, `whatsapp`, `audio`, `ocr`, `media`).
- Publish the package (`uv build` artifacts, Forgejo PyPI `uv publish`, OCI images
  `harbor.bzd.gg/bzd/llm-toolbox:slim|media`) once the release path is approved.
- Retire the per-server `servers/*` directories and their image builds in `.woodpecker/build.yaml`
  after all servers move into the package.

## Later
- Live smoke tests marked `live` (skipped by default) against real Woodpecker/Vikunja instances.
- Evaluate the default OCR engine (tesseract) and the optional `rapidocr` extra on the package
  images; keep `av>=19,<20` and Python `>=3.14` constraints.
