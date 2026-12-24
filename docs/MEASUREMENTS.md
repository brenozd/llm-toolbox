# Measurements — unified `llm-toolbox` image (before/after)

Measured 2026-12-24 on `prple` (x86_64, kernel 7.3.9-300.fc45.x86_64, Docker 29.10.2, cgroup v2).
BEFORE = per-server images built from `servers/*/Dockerfile` at git commit `4f84a9c` (worktree).
AFTER = `local/llm-toolbox:slim` and `:media` built from `docker/Dockerfile` at `e5753bc` (rebuilt;
the old `slim` tag was stale). Handshakes were real stdio JSON-RPC (`initialize` +
`notifications/initialized` + `tools/list`); RSS is `docker stats --no-stream` idle working set 2 s
after `tools/list`. Raw run details live in `.dev/package/measurements.md` (git-ignored).

## Target split update — 2026-12-24

Follow-up on the same host: `slim` now carries only the light servers (`vikunja`, `woodpecker`,
`actual-budget`, `document-ocr`), and the heavy extras moved to their own profile targets
(`whatsapp`, `audio`) while `media` carries only `storyboard-video`. Per-profile venvs drop the
unused extras, Tesseract/libmagic stay out of unrelated targets, the Chromium locale packs are
pruned to `en-US`/`pt-BR`, and site-packages `*.pyi`/`tests` are stripped. Plugin tags, CI build
steps and `scripts/release.py` follow the four tags.

| Artifact | Before (e5753bc) | After (4 profile targets) | Change |
|---|---:|---:|---:|
| `slim` | 633 MB (604.0 MiB) | 304 MB (289.8 MiB) | −329 MB (−52%) |
| `whatsapp` | — (was in `slim`) | 355 MB (338.1 MiB) | new tag |
| `audio` | — (was in `slim`) | 400 MB (381.9 MiB) | new tag |
| `media` | 1.89 GB (1806.8 MiB) | 1.39 GB (1325.7 MiB) | −500 MB (−28%) |
| slim+media apparent | 2411 MiB | 1694 MB (1615.5 MiB) | −795 MiB (−33%) |
| all tags apparent | 2532 MiB (7 old images) | 2449 MB (2335.6 MiB) | −196 MB |

Targets met: `slim` ≤ ~350 MB (304 MB) and `media` < 1.59 GB (1.39 GB). `media` is no longer a
superset of `slim`; each server's extra lives in exactly one tag.

Idle RSS (`docker stats` working set, MiB) and tool counts after `initialize` + `tools/list`:

| Server | Target | Before idle | After idle | Tools |
|---|---:|---:|---:|---:|
| woodpecker | `slim` | 52.59 | 51.17 | 29 |
| vikunja | `slim` | 51.71 | 50.74 | 9 |
| actual-budget | `slim` | start-only | start-only | — |
| document-ocr | `slim` | 56.20 | 55.57 | 1 |
| whatsapp | `whatsapp` | 92.76 | 89.97 | 12 |
| audio-transcribe | `audio` | 50.59 | 51.06 | 1 |
| storyboard-video | `media` | 52.54 | 52.54 | 24 |

`mcp list`/`doctor` in a target show unavailable extras as `extra=<name>:no`; `mcp start <name>`
prints `llm-toolbox: cannot start <name>: extra '<extra>' is not installed ...` and exits 1. Verified
on `slim` (`whatsapp`, `storyboard-video`) and `whatsapp` (`audio-transcribe`). Chromium still
launches in `media` after the locale prune.

## Disk

| Artifact | Size (`docker images`) | Image ID |
|---|---:|---|
| 7 old images (sum, apparent) | 2532 MiB (2.47 GiB) | — |
| `llm-toolbox:slim` | 633 MB (604 MiB) | `sha256:a2426903684b` |
| `llm-toolbox:media` | 1.89 GB (1807 MiB) | `sha256:139890b620b3` |
| slim+media (apparent sum) | 2411 MiB (2.35 GiB) | — |
| all 7 old images (dedup layer union) | 2330 MiB (2.28 GiB) | — |
| slim+media (dedup layer union) | 2187 MiB (2.14 GiB) | — |

Per old image: woodpecker 67 MB, vikunja 67 MB, actual-budget 104 MB, whatsapp 161 MB,
audio-transcribe 354 MB, document-ocr 292 MB, storyboard-video 1.61 GB.
Disk drops only ~121 MiB apparent / ~143 MiB (6%) deduplicated. `slim` (633 MB) exceeds the
~350 MB plan target and `media` (1.89 GB) exceeds the <1.59 GB target (it is larger than the old
storyboard-video image alone).

## Idle RAM per server (MiB, docker stats)

| Server | Old image | New image | Tools (old/new) |
|---|---:|---:|---:|
| woodpecker | 46.86 | 52.59 (slim) | 29/29 |
| vikunja | 45.07 | 51.71 (slim) | 9/9 |
| actual-budget | start-only | start-only | — (upstream Actual login in initialize lifespan fails both sides) |
| whatsapp | 78.58 | 92.76 (slim) | 12/12 |
| audio-transcribe | 66.09 | 50.59 (slim) | 1/1 |
| document-ocr | 51.70 | 56.20 (slim) | 1/1 |
| storyboard-video | 61.24 | 52.54 (media) | 24/24 |

`tools/list` also works for storyboard-video on `slim` (24 tools, same names) although the `media`
extra is not installed there.

## Lazy shim idle (no child, MiB)

- Host BEFORE (`python3 scripts/lazy-mcp.py --name <n> -- docker run …`): 19.05–19.06 for all 7.
- Host AFTER (`llm-toolbox mcp start <n> --lazy -- docker run …`): 18.04–18.07 for all 7.
- In-container AFTER slim (`docker run … mcp start <n> --lazy`): 16.16–16.61 per server.

## Concurrent RSS (MiB)

| Scenario | Result |
|---|---:|
| 7 old containers (6 runnable; actual-budget start-only) | 339.8 sum idle |
| 7 `mcp start` processes in one slim container (6 runnable) | max 345.6 (cgroup 351.2) |
| 7 `mcp start` processes in one media container (6 runnable) | max 374.8 (cgroup 479.4) |
| 7 `--lazy` shims in one slim container (all 7, no child) | max 112.3 |

Caveats: old image sizes built now differ from published Harbor tags because old Dockerfiles
unpinned `pip install` (e.g. audio 354 vs 322 MB, storyboard 1.61 vs 1.59 GB); `actual-budget`
cannot initialize without a reachable Actual server in either version (recorded start-only, no RSS);
concurrent values are idle maxima after handshake, not load peaks; cgroup `memory.current` includes
page cache. Old `old/llm-toolbox-*` images were left in the local daemon for traceability; temp
containers and the `4f84a9c` worktree were removed.
