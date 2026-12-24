# Install

`llm-toolbox` is one Python package (Python `>=3.14`) that carries the seven MCP servers, the
`llm-toolbox` CLI (with the lazy stdio shim built in), the reusable agent skills and the plugin
manifests. There are two ways to run the servers and one way to install the skills:

- **CLI** — install the package with `uv` or `pipx`, picking only the extras of the servers you
  use. The servers then run as local processes started by `llm-toolbox`.
- **Docker** — pull the tag for the server you use (`harbor.bzd.gg/bzd/llm-toolbox:slim` for the
  light servers, `:whatsapp`, `:audio`, `:media`); nothing but Docker is needed on the host.
- **Skills only** — Markdown and JS files the agent reads; no Python and no Docker needed.

## Requirements

- **`uv` or `pipx`** for the CLI path, **Docker** for the container path (or both: the plugin
  starts Docker containers through the local `llm-toolbox` CLI).
- **Python 3.14+** for the CLI path.
- **System tools for the CLI path**: `tesseract` (with `por`/`eng` language data) for
  `document-ocr`, `libmagic1` for `whatsapp`. `storyboard-video` needs Chromium, `ffmpeg`/`ffprobe`
  and the Pocket TTS binary, which are not Python wheels — run it from the `media` image.
- **Config files** (`actual-budget`, `woodpecker`, `vikunja`, `whatsapp`): see
  [Configure the servers](#configure-the-servers); every secret stays in those files.

## Install the CLI

With `uv`:

```bash
uv tool install 'llm-toolbox[all] @ git+https://git.bzd.gg/bzd/llm-toolbox@<tag>'
```

Or without installing, one command at a time:

```bash
uvx --from 'git+https://git.bzd.gg/bzd/llm-toolbox@<tag>[all]' llm-toolbox doctor
```

With `pipx`:

```bash
pipx install 'llm-toolbox[all] @ git+https://git.bzd.gg/bzd/llm-toolbox@<tag>'
```

If the Forgejo PyPI registry is enabled, the package can also come from it as a normal index
distribution:

```bash
uv tool install --index-url https://git.bzd.gg/api/packages/BZD/pypi/simple 'llm-toolbox[all]'
```

Install only the extras you need instead of `all`, e.g.
`'llm-toolbox[woodpecker,vikunja,ocr] @ git+https://git.bzd.gg/bzd/llm-toolbox@<tag>'`.
The extras are:

| Extra | Pulls in | Server |
|---|---|---|
| `vikunja` | nothing extra (base `mcp` + `httpx` only) | `vikunja` |
| `woodpecker` | nothing extra | `woodpecker` |
| `actual` | `actualpy` | `actual-budget` |
| `whatsapp` | `neonize`, `segno`, `av` | `whatsapp` |
| `audio` | `transcribe-cpp`, `huggingface_hub`, `numpy`, `av` | `audio-transcribe` |
| `ocr` | `pypdfium2`, `Pillow` (Tesseract is a system binary) | `document-ocr` |
| `rapidocr` | `rapidocr`, `onnxruntime` | optional `document-ocr` backend (`DOCUMENT_OCR_BACKEND=rapidocr`) |
| `media` | `playwright` | `storyboard-video` (browser, ffmpeg and TTS binary are not in the wheel — use the `media` image) |
| `all` | every runtime extra above except `rapidocr` | all servers |

`llm-toolbox mcp list` shows which extras are installed.

## Docker image

One image, four profile targets built from `docker/Dockerfile` and published to
`harbor.bzd.gg/bzd/llm-toolbox`. Each server's extra lives in exactly one target; the light servers
share `slim`.

| Tag | Contents | Measured size |
|---|---|---|
| `slim` | `python:3.14-slim` + the light servers (`vikunja`, `woodpecker`, `actual-budget`, `document-ocr`), Tesseract with `por`/`eng`/`osd` | 304 MB |
| `whatsapp` | `python:3.14-slim` + `whatsapp`: neonize, `segno`, PyAV (voice notes, no system `ffmpeg`), `libmagic1` | 355 MB |
| `audio` | `python:3.14-slim` + `audio-transcribe`: transcribe-cpp, `huggingface_hub`, `numpy`, PyAV | 400 MB |
| `media` | `python:3.14-slim` + `storyboard-video`: headless Chromium shell, static `ffmpeg`/`ffprobe`, Pocket TTS binary and its baked weights (`/opt/hf`, offline), `tcc` + `libc6-dev`, Xvfb/xterm/xdotool and fonts | 1.39 GB |

The entrypoint is `llm-toolbox`, so pass a subcommand:

```bash
docker pull harbor.bzd.gg/bzd/llm-toolbox:slim
docker run --rm harbor.bzd.gg/bzd/llm-toolbox:slim mcp list
docker run --rm harbor.bzd.gg/bzd/llm-toolbox:slim doctor
```

The containers run as uid `10001`. Mount a server config read-only at `/config/config.json` (the
default path) or point its `*_MCP_CONFIG` env var elsewhere; mount volumes at `/data` and `/work`.
`harbor.bzd.gg/bzd/llm-toolbox:<tag>` move with releases — pin a versioned tag or digest when
you need a fixed image. Per-server mounts (audio files, WhatsApp media/downloads, storyboard
repo/music/sfx) are in the docs linked below.

## Configure the servers

Every server has its own page in `docs/servers/<name>.md` and an example in
`docs/servers/<name>.example.json`. Copy the example to `~/.config/llm-toolbox/<name>.json` and
edit it; the CLI reads the path from the server's env var (there is no config in the package):

```bash
mkdir -p ~/.config/llm-toolbox
cp docs/servers/woodpecker.example.json ~/.config/llm-toolbox/woodpecker.json
export WOODPECKER_MCP_CONFIG="$HOME/.config/llm-toolbox/woodpecker.json"
```

Without the env var, the config path defaults to `/config/config.json` (the path used inside the
Docker image, where you mount the file instead of exporting a variable). Check any server with
`llm-toolbox config <name>`: it validates the file and prints a redacted copy (exit `1` if the
file is missing or invalid). When the file is right, the server is ready.

| Server | Extra | Config | Env var | Docs |
|---|---|---|---|---|
| `actual-budget` | `actual` | JSON: `server_url`, `password`, `file`, optional `encryption_password`, `data_dir` | `ACTUAL_MCP_CONFIG` | [docs/servers/actual-budget.md](docs/servers/actual-budget.md) |
| `woodpecker` | `woodpecker` | JSON: `base_url`, `token` | `WOODPECKER_MCP_CONFIG` | [docs/servers/woodpecker.md](docs/servers/woodpecker.md) |
| `vikunja` | `vikunja` | JSON: `base_url`, `token` | `VIKUNJA_MCP_CONFIG` | [docs/servers/vikunja.md](docs/servers/vikunja.md) |
| `whatsapp` | `whatsapp` | JSON: `data_dir`, `media_dir`, `allow_send`, `allowed_recipients`, `max_media_bytes`, optional `downloads_dir` | `WHATSAPP_MCP_CONFIG` | [docs/servers/whatsapp.md](docs/servers/whatsapp.md) |
| `audio-transcribe` | `audio` | no file; env `ASR_MODEL_REPO`, `ASR_MODEL_FILE` | — | [docs/servers/audio-transcribe.md](docs/servers/audio-transcribe.md) |
| `document-ocr` | `ocr` | no file; env `DOCUMENT_OCR_ROOTS`, `DOCUMENT_OCR_MAX_MB`, `DOCUMENT_OCR_MAX_PAGES`, `DOCUMENT_OCR_TIMEOUT_S`, `DOCUMENT_OCR_DPI`, `DOCUMENT_OCR_WORKERS`, `DOCUMENT_OCR_BACKEND` | — | [docs/servers/document-ocr.md](docs/servers/document-ocr.md) |
| `storyboard-video` | `media` | no file; env `STORYBOARD_*` and `STORYBOARD_ALLOW_EXEC` | — | [docs/servers/storyboard-video.md](docs/servers/storyboard-video.md) |

Examples: [actual-budget](docs/servers/actual-budget.example.json),
[woodpecker](docs/servers/woodpecker.example.json), [vikunja](docs/servers/vikunja.example.json),
[whatsapp](docs/servers/whatsapp.example.json), [audio-transcribe](docs/servers/audio-transcribe.example.json),
[document-ocr](docs/servers/document-ocr.example.json), [storyboard-video](docs/servers/storyboard-video.example.json).

Server-specific notes:

- **`actual-budget`** — keep `/data` on a volume (`actual-budget-data`): it holds the local SQLite
  snapshot so restarts sync incrementally. Inside Docker the Actual server is reached through
  `http://host.docker.internal:5006`.
- **`woodpecker`, `vikunja`** — a personal API token in the JSON file is the only credential.
- **`whatsapp`** — pair once, interactively, with `llm-toolbox login whatsapp` (QR on stderr; the
  session lives in the same `data_dir` the server uses). Sending is off until `allow_send` is
  `true`; the only readable folder for outgoing files is `media_dir` (mount it read-only). Pairing
  carries a real ban risk and the data dir is a full login — read the
  [honest limits](docs/servers/whatsapp.md#honest-limits) first. With `downloads_dir` set for
  sharing with the host, mount it at the same absolute path and add the host group with
  `--group-add`.
- **`document-ocr`** — Tesseract is the default backend (`por+eng`); `rapidocr` is optional and
  needs the `rapidocr` extra plus `DOCUMENT_OCR_BACKEND=rapidocr`. It only reads inside
  `DOCUMENT_OCR_ROOTS` (container default `/data`); run the container with `--network none` and
  mount the folder the `whatsapp` server downloads to.
- **`audio-transcribe`** — the first `transcribe` call downloads the ~740 MB GGUF model from Hugging
  Face into the Hugging Face cache (`~/.cache/huggingface`; mount it to keep it across container
  recreations). Input paths must be readable by the server process (the plugin mounts `$HOME`
  read-only).
- **`storyboard-video`** — only in the `media` image. Mount the repo read-only at `/repo` (start
  the client from the repo root), a volume at `/work`, and optionally the `music-search` and
  `screencapture` stage folders at `/music` and `/sfx`. The plugin has two entries for it:
  `storyboard-video` (captures without running repo code) and `storyboard-video-exec` (same image,
  `--network none`, `STORYBOARD_ALLOW_EXEC=1`, `--cap-add SETGID`). See its doc for the hardened
  run flags and the companion skills ([skills/storyboard-video](skills/storyboard-video),
  [skills/music-search](skills/music-search), [skills/screencapture](skills/screencapture)).

## Check and run

```bash
llm-toolbox mcp list                # servers, extra installed?, config valid?
llm-toolbox mcp list --json         # same, machine-readable
llm-toolbox config <name>           # resolved path, validation, redacted config (exit 1 if invalid)
llm-toolbox doctor                  # extras, server modules, config, system binaries
llm-toolbox doctor --probe          # + a real stdio initialize + tools/list handshake per server
llm-toolbox mcp start <name>        # run one server over stdio (foreground)
```

`doctor` checks each server's extra, its `server` module, its config file, and the system binaries
it needs (`tesseract`, `ffmpeg`/`ffprobe`), plus with `--probe` a 20 s stdio handshake that reports
the tool list or the first error. It always exits `0`, so read the per-server lines (or use
`--json`) to decide. `mcp start` fails (exit `1`) when the server itself cannot start — usually a
missing extra or an invalid config; `config` tells you which. An unknown server name exits `2`.

With a `uv` checkout, `python -m llm_toolbox ...` and `uv run llm-toolbox ...` run the same CLI.
With plain Docker, run `llm-toolbox ...` inside the image as in the container examples.

## Lazy start

`llm-toolbox mcp start <name> --lazy [--] [child argv...]` wraps the server in the lazy stdio shim
that ships in the package. The client sees a normal stdio
MCP server:

- `initialize`, the `*/list` calls and `ping` are answered from a cache written by an earlier run,
  so listing the server at session start does not spawn the real server.
- The first request that needs the real server (usually a tool call) spawns the child; its tool
  list is re-read and, if it changed, the cache is rewritten and
  `notifications/tools/list_changed` is sent.
- The child is stopped after `LAZY_MCP_IDLE_SECONDS` of idle time (default `600`, i.e. 10 minutes;
  `0` never stops). `whatsapp` sets `0`: its pairing session degrades when the process restarts, so
  it is never idle-killed.
- The cache lives under `LAZY_MCP_CACHE_DIR` (default
  `${XDG_CACHE_HOME:-~/.cache}/llm-toolbox/lazy-mcp`), one `<name>-<image tag>.json` file per
  entry, mode `0600`. The tag comes from the last argument of the child command.
- Regenerate one entry with `llm-toolbox mcp start <name> --lazy --refresh -- <child...>` (runs the
  child once, rewrites the cache and exits), or delete the cache directory.
- Without `--`, the child is the same CLI without the shim (`python -m llm_toolbox mcp start
  <name>`), which is what a local wheel install uses. With `--`, everything after it is the child
  command, typically a `docker run`.

A client entry that runs a server lazily from the unified image:

```json
{
  "mcpServers": {
    "vikunja": {
      "command": "llm-toolbox",
      "args": [
        "mcp", "start", "vikunja", "--lazy", "--",
        "docker", "run", "-i", "--rm",
        "-v", "/home/you/.config/llm-toolbox/vikunja.json:/config/config.json:ro",
        "harbor.bzd.gg/bzd/llm-toolbox:slim",
        "mcp", "start", "vikunja"
      ]
    }
  }
}
```

The same client JSON without the shim (or with a local install) drops `--lazy`, the leading
`mcp start`, and the `docker` child: `"command": "llm-toolbox", "args": ["mcp", "start",
"vikunja"]`. For a direct container entry:

```json
{
  "mcpServers": {
    "vikunja": {
      "command": "docker",
      "args": [
        "run", "-i", "--rm",
        "-v", "/home/you/.config/llm-toolbox/vikunja.json:/config/config.json:ro",
        "harbor.bzd.gg/bzd/llm-toolbox:slim",
        "mcp", "start", "vikunja"
      ]
    }
  }
}
```

Clients other than Claude Code do not expand `${HOME}`/`${PWD}` for you, so write absolute paths
in client JSON (`/home/you/...`). The cached `/mcp` listing is not proof that a config loaded: it
can come from the cache while `mcp start` would fail — run `llm-toolbox doctor` (or `config <name>`)
after editing a config or on a new machine. On the first tool call, allow for the container start
(and `docker pull` if the tag is not local yet): raise `MCP_TIMEOUT` in Claude Code or
`docker pull harbor.bzd.gg/bzd/llm-toolbox:slim` first.

## Resource usage

Disk:

- `harbor.bzd.gg/bzd/llm-toolbox:slim` is **633 MB** and `media` is **1.89 GB** (measured sizes).
  One `slim` + one `media` image replaces the seven per-server images, which totaled ~2.6 GB.
- The `audio-transcribe` model (~740 MB GGUF) is downloaded to the Hugging Face cache on first
  use, not shipped in the image; mount `~/.cache/huggingface` to keep it. Optional RapidOCR adds
  more wheels through the `rapidocr` extra.
- Data volumes grow with use: `/data` for the `actual-budget` snapshot and the `whatsapp` session
  and message database, `/work` for storyboard captures, audio and renders, plus downloads (each
  item capped by `max_media_bytes`, default 64 MiB). The lazy cache is one small JSON per entry.

Memory:

- Per-server idle RSS and the host shim's RSS are **TBD** — the measurement pass has not run yet.
  Design-wise, `--lazy` is what keeps idle memory near zero: unless `--lazy` is passed, a server
  starts as soon as the client connects and stays up for the whole session; with `--lazy`, the
  container/process only exists while a tool call is in flight or within the idle window
  (`LAZY_MCP_IDLE_SECONDS`, default 10 minutes).
- `document-ocr`'s default Tesseract backend is the light choice; the optional RapidOCR backend is
  several times slower and uses much more RAM, so leave it on Tesseract unless you need it.

## Claude Code

Recommended — add this repo as a plugin marketplace, then install the plugin (pulls all skills
and the MCP entries at once, updates with `/plugin marketplace update`):

```
/plugin marketplace add https://github.com/brenozd/llm-toolbox.git
/plugin install llm-toolbox@llm-toolbox
```

(`owner/repo` shorthand also works here, since the repo lives on github.com.)

Local checkout instead of a remote add:

```
/plugin marketplace add /path/to/llm-toolbox
/plugin install llm-toolbox@llm-toolbox
```

The plugin's MCP entries start each server through the CLI:
`llm-toolbox mcp start <name> --lazy -- docker run -i --rm ... llm-toolbox:<tag> mcp start <name>`
(and the `storyboard-video` / `storyboard-video-exec` pair). So keep the `llm-toolbox` CLI (see
[Install the CLI](#install-the-cli)) and Docker on `PATH`; the containers are pulled on first use.
`actual-budget`, `woodpecker`, `vikunja` and `document-ocr` use `slim`, `whatsapp` uses
`whatsapp`, `audio-transcribe` uses `audio`, and the two storyboard entries use `media`. Each
server's env var and config
mount are described in its `docs/servers/<name>.md` page (and the plugin sets the env vars it
needs itself).

Manual alternative — symlink individual skills instead of the whole plugin:

```bash
# all projects
ln -s "$(pwd)/skills/screencapture" ~/.claude/skills/screencapture

# one project only
ln -s "$(pwd)/skills/screencapture" /path/to/project/.claude/skills/screencapture
```

Some skills (`guided-build`) expect the
[ponytail](https://github.com/DietrichGebert/ponytail) plugin — install
it separately per its own docs.

## Gemini CLI

Gemini CLI reads the same `SKILL.md` format natively. Symlink or copy the
same skill directories:

```bash
# user-wide
ln -s "$(pwd)/skills/screencapture" ~/.gemini/skills/screencapture

# workspace only
ln -s "$(pwd)/skills/screencapture" /path/to/project/.gemini/skills/screencapture
```

To share one copy across Gemini CLI, Cursor, and Codex CLI, symlink into
`.agents/skills/` (or `~/.agents/skills/`) instead — that path is an
emerging cross-tool convention those agents also read. Claude Code does not
read `.agents/skills/` yet, so use the Claude Code steps above for that tool.

## Pi

[Pi](https://pi.dev) discovers pi-packages via `package.json`'s `pi.skills` field —
this repo already declares one, so a plain package install pulls all skills:

```
pi install git:github.com/brenozd/llm-toolbox
```

Or from a local checkout:

```
pi install /path/to/llm-toolbox
```

`pi list` confirms it's registered; `pi remove git:github.com/brenozd/llm-toolbox`
uninstalls it. The MCP servers come from `pi-mcp.json` (`pi.mcp` in `package.json`),
generated from `.claude-plugin/plugin.json` by `scripts/release.py`, so edit the plugin file only.
They show up as `llm-toolbox__<server>` and need Docker and the `llm-toolbox` CLI on `PATH`.

## Other SKILL.md-compatible agents

Cursor, Codex CLI, and VS Code Copilot also read `SKILL.md` unmodified —
symlink into whichever skills directory each tool documents, or into the
shared `.agents/skills/` path above. For the MCP servers, register the JSON in
[Lazy start](#lazy-start) (or the manual JSON in each `docs/servers/<name>.md`
under `## Run`); `llm-toolbox doctor --probe` checks that the command works.

## From a local checkout

```bash
uv sync --all-extras
uv run llm-toolbox doctor
```

To build the container targets locally (from the repository root):

```bash
docker build --target slim -t local/llm-toolbox:slim .
docker build --target media -t local/llm-toolbox:media .
```

The published image pins, version bumps and derived plugin/README files are handled by
`scripts/release.py`; do not hand-edit `plugin.json`, `pi-mcp.json`, `marketplace.json`,
`package.json` or the image pins.
