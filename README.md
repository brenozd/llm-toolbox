# llm-toolbox

MCP servers, a CLI, reusable agent skills and Pi extensions, shipped as one Python package and
one OCI image repository (`slim`, `whatsapp`, `audio` and `media` targets).

> This repository is a public mirror. The origin is self-hosted: CI runs on a
> self-hosted Woodpecker instance and OCI images are published to `harbor.bzd.gg`.

<img src="icon.svg" width="64" height="64" alt="llm-toolbox icon">

## Overview

- **MCP servers** — one `llm-toolbox` package (`llm-toolbox mcp start <name>`) and one container
  image repository, `harbor.bzd.gg/bzd/llm-toolbox`, with four profile tags:
  - `slim` — the light servers (`vikunja`, `woodpecker`, `actual-budget`, `document-ocr`); system
    packages include Tesseract and no compiler toolchain.
  - `whatsapp` — the `whatsapp` server (neonize, PyAV, `libmagic1`).
  - `audio` — the `audio-transcribe` server (transcribe-cpp, PyAV, numpy, huggingface_hub).
  - `media` — the `storyboard-video` server: Chromium, static ffmpeg/ffprobe, Pocket TTS and baked
    `/opt/hf` weights.
  The plugin runs every entry through `llm-toolbox mcp start <name> --lazy` on the host, a
  stdlib-only lazy shim that answers the MCP handshake from a cache and starts the container
  only when a tool is actually called (see [Resource usage](#resource-usage-and-lazy-loading)).
- **CLI** — `llm-toolbox mcp list`, `llm-toolbox mcp start <name> [--lazy]`, `llm-toolbox config`,
  `llm-toolbox doctor` and `llm-toolbox login whatsapp`.
- **Skills** — `SKILL.md` workflows shared by Claude Code, Pi, Gemini CLI and other
  `SKILL.md`-compatible agents.
- **Extensions** — Pi extensions (`extensions/tutor`, `extensions/safe-bash`) shipped with the package.

Everything here is deliberately small: each server is a single-purpose Python MCP server, each
skill is a set of instructions, and no server runs longer than it is being used — with one
deliberate exception, `whatsapp`, which is never idle-stopped (its pairing session degrades on
restart, so it runs with `LAZY_MCP_IDLE_SECONDS=0`; see
[Resource usage](#resource-usage-and-lazy-loading)).

### Agents

Subagents moved to the personal `bpi` repo (`~/Documents/Breno/bpi`), which symlinks them into
`~/.pi/agent/agents` and declares them as a Pi package (`pi.subagents.agents` in its
`package.json`). This repo no longer ships any.

### Icon

- [`icon.svg`](icon.svg) — light background.
- [`icon-dark.svg`](icon-dark.svg) — dark background.
- [`icon-mono.svg`](icon-mono.svg) — single color, uses `currentColor` (set `color` on a parent).

## Quick start

Install the CLI on the host (the plugin's lazy wrapper needs it; Docker is still required for the
servers):

```bash
uv tool install git+https://git.bzd.gg/BZD/llm-toolbox@v3.0.2
```

If the Forgejo PyPI registry is enabled, `uv tool install --index https://git.bzd.gg/api/packages/BZD/pypi/simple llm-toolbox`
also works. Check the install with `llm-toolbox mcp list`.

Claude Code:

```
/plugin marketplace add https://github.com/brenozd/llm-toolbox.git
/plugin install llm-toolbox@llm-toolbox
```

[Pi](https://pi.dev):

```
pi install git:github.com/brenozd/llm-toolbox
```

Local checkouts, manual skill symlinks, Gemini CLI, Cursor, Codex CLI, and the JSON for non-plugin
MCP clients are in [INSTALL.md](INSTALL.md).

## Image

| Image | Targets | Version |
| --- | --- | --- |
| [`harbor.bzd.gg/bzd/llm-toolbox`](https://harbor.bzd.gg/harbor/projects/bzd/repositories/llm-toolbox) | `slim`, `whatsapp`, `audio`, `media` (plus `<target>-<version>`) | `3.0.2` |

## Servers

| Server | What it does | Doc | Image target | Mounts |
| --- | --- | --- | --- | --- |
| `actual-budget` | Accounts, transactions, categories and budgets of an [Actual Budget](https://actualbudget.org) instance | [`docs/servers/actual-budget`](docs/servers/actual-budget.md) | `slim` | `~/.config/llm-toolbox/actual-budget.json` read-only; volume `actual-budget-data` |
| `woodpecker` | Orgs, repos, pipelines, secrets and registries of a [Woodpecker CI/CD](https://woodpecker-ci.org) instance | [`docs/servers/woodpecker`](docs/servers/woodpecker.md) | `slim` | `~/.config/llm-toolbox/woodpecker.json` read-only |
| `vikunja` | Projects, tasks, comments and labels of a [Vikunja](https://vikunja.io) instance | [`docs/servers/vikunja`](docs/servers/vikunja.md) | `slim` | `~/.config/llm-toolbox/vikunja.json` read-only |
| `audio-transcribe` | Speech-to-text transcription via Parakeet (transcribe-cpp) | [`docs/servers/audio-transcribe`](docs/servers/audio-transcribe.md) | `audio` | `$HOME` read-only; `~/.cache/huggingface` read-write for model weights |
| `document-ocr` | Text from images and PDFs: embedded text layer first, Tesseract otherwise | [`docs/servers/document-ocr`](docs/servers/document-ocr.md) | `slim` | `~/.config/llm-toolbox/whatsapp-downloads` read-only (the whatsapp server's download root) |
| `whatsapp` | Read WhatsApp chats and, opt-in, send messages through an in-process whatsmeow client (neonize) | [`docs/servers/whatsapp`](docs/servers/whatsapp.md) | `whatsapp` | `~/.config/llm-toolbox/whatsapp.json` read-only; volume `whatsapp-data`; `whatsapp-media` read-only; `whatsapp-downloads` read-write |
| `storyboard-video` | Turns a repo (web, CLI or GUI) into an evidence-checked promo video: scan, capture, validate spec, render MP4, verify | [`docs/servers/storyboard-video`](docs/servers/storyboard-video.md) | `media` | `${PWD}` read-only at `/repo`; volume `storyboard-video-work`; `~/.cache/storyboard-video/music` and `/sfx` read-only |

`storyboard-video-exec` is the same `media` image as a second entry with `--network none` and
`STORYBOARD_ALLOW_EXEC=1`: it runs the commands (CLI/GUI captures) that the base entry refuses.
All versions come from a single source, `src/llm_toolbox/__init__.py`; `scripts/release.py`
keeps the plugin/package versions, image tags and README cell in sync.

## Skills

| Skill | What it does |
| --- | --- |
| [`skills/code-tutor`](skills/code-tutor/) | Programming tutor that reviews your real code (git diff) on language, domain and project layers; gives the smallest useful hint and the why, never edits files. The Pi extension `/tutor` adds a toggle, an edit/write block and an auto-review watcher. |
| [`skills/distrobox`](skills/distrobox/) | Persistent per-project distrobox container (Ubuntu 24.04, systemd) to build and test code isolated from the host. |
| [`skills/freecad-part`](skills/freecad-part/) | Models a 3D-printable (FDM) part in FreeCAD: interview, spec in mm, `p_`/`d_` spreadsheets with aliases, PartDesign, then lint (names, spreadsheets, units, fillet) and 3MF export. |
| [`skills/grilling`](skills/grilling/) | Relentless decision-tree interview, one round of questions at a time, each with a recommended answer, to stress-test a plan; adapted from mattpocock/skills. |
| [`skills/guided-build`](skills/guided-build/) | Goal-first, checkpoint-driven build: interviews you for the real goal, researches the web, plans in buckets, stress-tests the plan with experts and an adversarial review, then verifies each bucket. |
| [`skills/icon-search`](skills/icon-search/) | Search SVG icons by keyword with licenses (Iconify, OpenIconLibrary, Flaticon). |
| [`skills/image`](skills/image/) | Light image editing with Python + Pillow: crop, rotate, resize, blur, grayscale, watermark, format conversion (PNG/JPEG/WebP). |
| [`skills/music-search`](skills/music-search/) | Finds a licence-cleared music bed (Openverse, Internet Archive; `--kind sfx` for CC0 sound effects), verifies the licence at the origin and stages it for storyboard-video. |
| [`skills/openscad-part`](skills/openscad-part/) | Models a 3D-printable (FDM) part in OpenSCAD: interview, spec in mm, `.scad` with minimal inputs, then gate checks (mesh, bbox, volume, overhang) plus an adversarial review. |
| [`skills/pr-opener`](skills/pr-opener/) | Opens a PR: verifies work, drafts title/body from the diff vs base, pushes, creates a draft PR (forge-agnostic: gh/tea/glab/Forgejo). |
| [`skills/screencapture`](skills/screencapture/) | Captures desktop/web screenshots and scripted videos/GIFs (terminal, web, desktop) on Linux, macOS and Windows. |
| [`skills/security-review`](skills/security-review/) | Orchestrates an authorized review: takes a signed scope, routes to the web/API, C, container or Kubernetes profile, and ships only reports whose PoCs a validator re-executed. |
| [`skills/security-review-binary-c`](skills/security-review-binary-c/) | Memory-safety review of local C: ASan builds, AFL++ campaigns, gdb/frida triage and a re-executable PoC per finding. |
| [`skills/security-review-containers`](skills/security-review-containers/) | Static review of Dockerfiles, compose files and Quadlet units: hadolint/trivy/grype when present, a field-by-field checklist, and a re-executable checker PoC per finding. |
| [`skills/security-review-kubernetes`](skills/security-review-kubernetes/) | Static review of K8s manifests, Helm charts and Kustomize overlays: offline rendering, Pod Security Standards, RBAC escalation and NetworkPolicy, with a re-executable checker PoC per finding. |
| [`skills/security-review-web-api`](skills/security-review-web-api/) | HTTP/API review (curl, nuclei, sqlmap) with a PoC plus negative control per finding, emitted as a closed JSON report. |
| [`skills/storyboard-video`](skills/storyboard-video/) | Workflow for the storyboard-video MCP: honest storyboard from the code, review stills, render, verify. |
| [`skills/svg-generator`](skills/svg-generator/) | Hand-writes SVG markup in a write, render, self-evaluate, revise loop. |
| [`skills/systematic-review`](skills/systematic-review/) | PRISMA-informed, LLM-assisted systematic literature review end to end: protocol, multi-source search, dedupe, two-pass screening with human arbitration, extraction, appraisal, snowballing, synthesis and a citation-verified report. |
| [`skills/tech-blog-post`](skills/tech-blog-post/) | Writes a technical blog post (raw Markdown with frontmatter for Astro/Hugo) from something you actually did, in a direct, opinionated senior-dev voice. |
| [`skills/ui-review`](skills/ui-review/) | Full multi-agent web UI review (UX, visual, a11y, responsiveness) consolidated into one prioritized P0-P3 report. |
| [`skills/wiki-writing`](skills/wiki-writing/) | Writes or audits dense, verified technical wiki pages (reference, explanation, runbook, ADR, postmortem) with a numbers-consistency check and an independent review. |

Some skills (`guided-build`) also expect the [ponytail](https://github.com/DietrichGebert/ponytail) plugin, installed separately.

## Configuration and requirements

- **Docker** — every MCP server runs as a container from `harbor.bzd.gg/bzd/llm-toolbox`, on the
  tag for its target (`slim`, `whatsapp`, `audio` or `media` depending on the entry).
- **llm-toolbox CLI** — install with `uv tool install` (single Python package, no repo checkout);
  the plugin entries use `llm-toolbox mcp start <name> --lazy` to keep containers stopped until a
  tool call. The image itself ships the same CLI as its entrypoint, so plain `docker run ... <image>
  mcp start <name>` works too.
- **Config files** — `actual-budget`, `woodpecker`, `vikunja` and `whatsapp` read a JSON file from
  `~/.config/llm-toolbox/<server>.json` (see each server's doc under `docs/servers/` for the example;
  the files are mounted read-only). `document-ocr` reads documents from
  `~/.config/llm-toolbox/whatsapp-downloads`, `whatsapp` sends files from
  `~/.config/llm-toolbox/whatsapp-media`, and `audio-transcribe` mounts `$HOME` read-only instead
  of taking a config.

Setup steps, per-client instructions and the manual JSON are in [INSTALL.md](INSTALL.md).

## Resource usage and lazy loading

Idle MCP servers are the main cost of a toolbox like this, so every entry in
`.claude-plugin/plugin.json` is wrapped in the package's lazy shim:

```
llm-toolbox mcp start <name> --lazy -- docker run -i --rm ... harbor.bzd.gg/bzd/llm-toolbox:<slim|whatsapp|audio|media> mcp start <name>
```

- `/mcp` still lists the server as connected and shows its tools immediately: `initialize`,
  `tools/list`, `resources/list`, `prompts/list` and `ping` are answered from a cache written by an
  earlier run. No container starts for them.
- The first request that needs the real server (usually `tools/call`) spawns it, and the tool list
  is re-read; if the image changed its tool list, the cache is rewritten and
  `notifications/tools/list_changed` is sent.
- The container is stopped again after it goes idle: no request in flight and no traffic for
  `LAZY_MCP_IDLE_SECONDS` (default `600`, i.e. 10 minutes; `0` disables the idle stop).
- The first call of a session pays the `docker run`, including a `docker pull` when the image tag is
  not local yet. If a client times out on that call (Claude Code's `MCP_TIMEOUT`), raise it or pull
  the image up front with `docker pull harbor.bzd.gg/bzd/llm-toolbox:<tag>`.
- Environment variables: `LAZY_MCP_IDLE_SECONDS` as above, and `LAZY_MCP_CACHE_DIR` to move the
  cache (default `${XDG_CACHE_HOME:-~/.cache}/llm-toolbox/lazy-mcp`, one `<entry>-<image tag>.json`
  file per server, mode `0600`).
- Refresh the cache by deleting that directory, or by regenerating one entry:
  `llm-toolbox mcp start <name> --refresh -- docker run -i --rm harbor.bzd.gg/bzd/llm-toolbox:<tag> mcp start <name>`.
- `whatsapp` sets `LAZY_MCP_IDLE_SECONDS=0`: its pairing session degrades when the container is
  restarted, so it is never idle-killed.
- Pi does not use the host shim: `pi-mcp.json` holds the plain `docker run ... mcp start <name>`
  command and the Pi adapter is already lazy by itself.

## Development

```bash
# validate plugin entries, the `-exec` invariant, skill docs and README coverage (stdlib only)
python3 scripts/validate-plugin.py

# version/derived-file checks; `bump` rewrites the single source and every derived file
python3 scripts/release.py check
python3 scripts/release.py bump patch

# script tests
python3 scripts/test_validate_plugin.py

# the package tests (pure + stdio integration)
uv run pytest -q

# build the four image targets
docker build --target slim -t harbor.bzd.gg/bzd/llm-toolbox:slim .
docker build --target whatsapp -t harbor.bzd.gg/bzd/llm-toolbox:whatsapp .
docker build --target audio -t harbor.bzd.gg/bzd/llm-toolbox:audio .
docker build --target media -t harbor.bzd.gg/bzd/llm-toolbox:media .
```

The single version source is `src/llm_toolbox/__init__.py` (`__version__`); `scripts/release.py`
derives the plugin/marketplace/package versions, the README version cell, the buildx
`slim-<ver>`, `whatsapp-<ver>`, `audio-<ver>` and `media-<ver>` tags in `.woodpecker/build.yaml`, the
skill `metadata.version`/`requires-mcp` frontmatter and `pi-mcp.json` from the plugin entries. Do not
hand-edit those.

## Security

- Every mount is read-only unless the server has to write: config files, `$HOME`
  (`audio-transcribe`), the storyboard repo, music and sound effects, WhatsApp media. The only
  read-write mounts are the data volumes (`actual-budget-data`, `whatsapp-data`,
  `storyboard-video-work`), the Hugging Face model cache, and the WhatsApp download root.
- `document-ocr` runs with `--network none` and `--group-add 1000`, and can only read paths under
  `~/.config/llm-toolbox/whatsapp-downloads`.
- `storyboard-video` runs hardened: `--cap-drop ALL`, `--security-opt no-new-privileges`,
  `--read-only` with `tmpfs` for `/tmp` and `/root`, `--pids-limit 256`, and the repo mounted
  read-only. The `storyboard-video-exec` twin adds `--cap-add SETGID`, drops the network entirely
  and only then allows command execution.
- `whatsapp` talks to WhatsApp Web, an unofficial protocol: pairing a number carries a real ban
  risk, and the `whatsapp-data` volume is a full login. Sending tools do not even exist unless you
  set `allow_send` (default `false`). Read the
  [honest limits](docs/servers/whatsapp.md#honest-limits) before pairing.
- MCP servers get no host secrets beyond the config files you mount; nothing in this repo ships
  credentials.

## License

MIT — see [LICENSE](LICENSE).
