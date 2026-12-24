# TODO

- [ ] release: publish `harbor.bzd.gg/bzd/llm-toolbox:slim|whatsapp|audio|media` from CI and tag the repo; keep the old per-server Harbor repositories for one release cycle, then remove them
- [ ] release: enable Forgejo PyPI packages (`pulumi up` in the homelab), then publish with `uv publish --publish-url https://git.bzd.gg/api/packages/BZD/pypi`; verify both `uv tool install git+https://git.bzd.gg/bzd/llm-toolbox@<tag>` and the Forgejo index install with `uvx` and `pipx` (with extras)
- [ ] measure: wave-3 measurement table in `.dev/package/measurements.md` — image sizes recorded (`slim` 304 MB, `whatsapp` 355 MB, `audio` 400 MB, `media` 1.39 GB), idle RSS per server, host shim RSS and cold start still TBD
- [ ] arm64: build and publish `slim`/`whatsapp`/`audio`/`media` for arm64 (the Dockerfile already pins arm64 ffmpeg and Pocket TTS); `neonize` runtime and `transcribe-cpp` aarch64 wheels are untested
- [ ] docs: refresh `docs/servers/*.md` Run/Image snippets — several still show the old per-server images and example-config filenames instead of the unified image and `docs/servers/<name>.example.json`
- [ ] optional: `llm-toolbox serve` unit (streamable HTTP endpoint, auth, status page) — deferred out of the package migration
- [ ] screencapture: `--region`/`--window` for `--record desktop` (spectacle -R r|w, wf-recorder -g, x11grab offset); desktop mode is still untested
- [ ] screencapture: Wayland-only apps via a nested compositor (cage/weston + wtype/ydotool)
- [ ] host: `sudo dnf install xdotool util-linux-script`, then re-run term/gui recordings without the /tmp rpms
