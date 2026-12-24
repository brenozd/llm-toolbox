# Measurements — unified `llm-toolbox` image (before/after)

Measured 2026-12-24 on `prple` (x86_64, kernel 7.3.9-300.fc45.x86_64, Docker 29.10.2, cgroup v2).
BEFORE = per-server images built from `servers/*/Dockerfile` at git commit `4f84a9c` (worktree).
AFTER = `local/llm-toolbox:slim` and `:media` built from `docker/Dockerfile` at `e5753bc` (rebuilt;
the old `slim` tag was stale). Handshakes were real stdio JSON-RPC (`initialize` +
`notifications/initialized` + `tools/list`); RSS is `docker stats --no-stream` idle working set 2 s
after `tools/list`. Raw run details live in `.dev/package/measurements.md` (git-ignored).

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
