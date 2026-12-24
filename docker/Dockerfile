# syntax=docker/dockerfile:1
# Unified llm-toolbox image, four profile targets:
#   slim     - light servers: vikunja, woodpecker, actual-budget, document-ocr (tesseract)
#   whatsapp - the whatsapp server (neonize, PyAV, segno, libmagic)
#   audio    - the audio-transcribe server (transcribe-cpp, numpy, PyAV, huggingface_hub)
#   media    - the storyboard-video server (Chromium, static ffmpeg, Pocket TTS and baked /opt/hf weights)
# Build stages carry uv and the download/compile tooling; only the finished venv and runtime assets
# reach the final images.

FROM python:3.14-slim AS build-base
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /uvx /bin/
ENV UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /src

# Each profile gets its own venv with only the extras its servers import. Dependencies are a layer
# of their own, keyed on pyproject.toml + uv.lock, so source edits do not re-resolve them.

FROM build-base AS build-slim
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv sync --frozen --no-dev --no-install-project \
      --extra vikunja --extra woodpecker --extra actual --extra ocr
COPY . .
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable \
      --extra vikunja --extra woodpecker --extra actual --extra ocr \
 && find /opt/venv -type f \( -name '*.pyi' -o -name '*.pyc' \) -delete \
 && find /opt/venv -type d -name '__pycache__' -prune -exec rm -rf {} + \
 && find /opt/venv/lib/python3.14/site-packages -mindepth 2 -type d \( -name tests -o -name test \) -prune -exec rm -rf {} +

FROM build-base AS build-whatsapp
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv sync --frozen --no-dev --no-install-project --extra whatsapp
COPY . .
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable --extra whatsapp \
 && find /opt/venv -type f \( -name '*.pyi' -o -name '*.pyc' \) -delete \
 && find /opt/venv -type d -name '__pycache__' -prune -exec rm -rf {} + \
 && find /opt/venv/lib/python3.14/site-packages -mindepth 2 -type d \( -name tests -o -name test \) -prune -exec rm -rf {} +

FROM build-base AS build-audio
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv sync --frozen --no-dev --no-install-project --extra audio
COPY . .
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable --extra audio \
 && find /opt/venv -type f \( -name '*.pyi' -o -name '*.pyc' \) -delete \
 && find /opt/venv -type d -name '__pycache__' -prune -exec rm -rf {} + \
 && find /opt/venv/lib/python3.14/site-packages -mindepth 2 -type d \( -name tests -o -name test \) -prune -exec rm -rf {} +

# Media build stage: the media extra plus every non-Python asset (Chromium shell, static ffmpeg,
# Pocket TTS binary, warmed HF cache) for the media target.
FROM build-base AS build-media
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv sync --frozen --no-dev --no-install-project --extra media
COPY . .
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable --extra media \
 && find /opt/venv -type f \( -name '*.pyi' -o -name '*.pyc' \) -delete \
 && find /opt/venv -type d -name '__pycache__' -prune -exec rm -rf {} + \
 && find /opt/venv/lib/python3.14/site-packages -mindepth 2 -type d \( -name tests -o -name test \) -prune -exec rm -rf {} +
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates xz-utils \
 && rm -rf /var/lib/apt/lists/*

# Playwright's own chromium shell (--only-shell: every launch here is headless); the shared libraries
# it links are apt-installed in the media runtime stage, so no --with-deps here. The browser UI strings
# are unused, so only the English and Portuguese locale packs are kept (~50 MB saved).
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN /opt/venv/bin/python -m playwright install --only-shell chromium \
 && find /ms-playwright -path '*/locales/*' -type f ! -name 'en-US.pak' ! -name 'pt-BR.pak' -delete

# Static ffmpeg + ffprobe (libx264, libass, loudnorm, x11grab via xcb): ~150 MB instead of Debian's
# ffmpeg and its Mesa/LLVM/GL dependency tree. Pinned by sha256; when upstream publishes a new release
# the build fails loudly here -- bump both sums together.
ARG TARGETARCH
RUN case "$TARGETARCH" in \
      amd64) A=amd64; SUM=abda8d77ce8309141f83ab8edf0596834087c52467f6badf376a6a2a4c87cf67 ;; \
      arm64) A=arm64; SUM=f4149bb2b0784e30e99bdda85471c9b5930d3402014e934a5098b41d0f7201b1 ;; \
      *) echo "unsupported arch: $TARGETARCH" >&2; exit 1 ;; \
    esac \
 && curl -fsSL -o /tmp/ff.txz https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-$A-static.tar.xz \
 && echo "$SUM  /tmp/ff.txz" | sha256sum -c - \
 && mkdir -p /ff && tar -xJf /tmp/ff.txz -C /ff --strip-components=1 --wildcards '*/ffmpeg' '*/ffprobe' \
 && rm /tmp/ff.txz

# Offline narration: Pocket TTS (Kyutai), a standalone CPU-only Rust binary (no Python, no torch, no G2P
# library). The binary is sha256-checked per arch; the weights of both languages and of every catalogue
# voice (voices.py) are pulled into /opt/hf once, at build time, by synthesizing a word with each: the
# container then runs with HF_HUB_OFFLINE=1 and never reaches the network.
ARG POCKET_TTS=v4.0.1
# the asset name carries the crate version, not the release tag; the sha256 below pins both
ARG POCKET_TTS_CRATE=3.3.0
RUN case "$TARGETARCH" in \
      amd64) T=x86_64-unknown-linux-gnu; SUM=9abff0aa138a804e44052952d8c3bdaae247fb267ca8f4b83fe178897d1a0559 ;; \
      arm64) T=aarch64-unknown-linux-gnu; SUM=2b9a727bffd86ea6d73370d675cbd91a7db118f11b7f5a60343c2d5da12b187a ;; \
      *) echo "unsupported arch: $TARGETARCH" >&2; exit 1 ;; \
    esac \
 && F=pocket-tts-$POCKET_TTS_CRATE-$T.tar.gz \
 && curl -fsSL -O https://github.com/kyutai-labs/pocket-tts/releases/download/$POCKET_TTS/$F \
 && echo "$SUM  $F" | sha256sum -c - \
 && mkdir -p /opt/pocket-tts && tar xzf $F -C /opt/pocket-tts --strip-components=1 && rm $F
# voices.py moves from servers/storyboard-video into the package during the server migration; accept
# either path until the old tree is gone.
RUN set -eu; \
    V=/src/src/llm_toolbox/servers/storyboard_video/voices.py; \
    [ -f "$V" ] || V=/src/servers/storyboard-video/storyboard_video_mcp/voices.py; \
    names() { /opt/venv/bin/python -c 'import importlib.util, sys; s = importlib.util.spec_from_file_location("voices", sys.argv[1]); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); print(*m.names(sys.argv[2]))' "$V" "$1"; }; \
    for L in english portuguese; do \
      TAG=$([ "$L" = english ] && echo en || echo pt-BR); \
      for VOICE in $(names "$TAG"); do \
        HF_HOME=/opt/hf /opt/pocket-tts/pocket-tts generate -q --language "$L" --voice "$VOICE" --text "Ok." --output-path /tmp/warm.wav || exit 1; \
      done; \
    done; rm -f /tmp/warm.wav

# Runtime base shared by all targets: CA bundles and an unprivileged user. Per-target apt packages
# (tesseract for slim, libmagic for whatsapp, X/GL/font libs for media) stay out of unrelated images.
FROM python:3.14-slim AS runtime-base
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && rm -rf /var/lib/apt/lists/* /usr/share/doc /usr/share/man \
 && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin llm \
 && install -d -o 10001 -g 10001 /work /data \
 && install -d /config
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

FROM runtime-base AS slim
# tesseract is the default OCR engine (rapidocr stays optional and is not installed).
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      tesseract-ocr tesseract-ocr-por tesseract-ocr-eng tesseract-ocr-osd \
 && rm -rf /var/lib/apt/lists/* /usr/share/doc /usr/share/man
COPY --from=build-slim /opt/venv /opt/venv
USER 10001
VOLUME ["/work"]
ENTRYPOINT ["llm-toolbox"]

FROM runtime-base AS whatsapp
# libmagic1 backs python-magic at neonize import time.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libmagic1t64 \
 && rm -rf /var/lib/apt/lists/* /usr/share/doc /usr/share/man
COPY --from=build-whatsapp /opt/venv /opt/venv
USER 10001
VOLUME ["/work"]
ENTRYPOINT ["llm-toolbox"]

FROM runtime-base AS audio
COPY --from=build-audio /opt/venv /opt/venv
USER 10001
VOLUME ["/work"]
ENTRYPOINT ["llm-toolbox"]

FROM runtime-base AS media
# Runtime packages only. Xvfb/xterm/xdotool/x11-utils drive capture_terminal_session; tcc + libc6-dev
# let a CLI demo compile its sample program inside the container (xterm needs CAP_SETGID: run the exec
# entry with --cap-drop ALL --cap-add SETGID); the old heavy compiler is gone. The rest are the shared
# libraries chrome-headless-shell links (what `playwright install-deps` lists, minus Mesa/LLVM/GL: the
# shell renders with its bundled SwiftShader). Mesa is the weight: xvfb -> libgl1 -> libglx0 ->
# libglx-mesa0 -> mesa-libgallium -> LLVM + z3 (~200 MB), and libgbm1 -> mesa-libgallium. Xvfb and
# chromium never open a GL/GBM device here, so x11-utils/xvfb/libgl1/libglx0 and libgbm1 are unpacked
# with dpkg --force-depends and the Mesa driver stack is left out.
# Fonts: DejaVu + Inter for the renderer, Noto Color Emoji for emoji in captured pages; CJK fonts are left out.
RUN apt-get update && apt-get install -y --no-install-recommends \
      tcc libc6-dev \
      xterm xdotool \
      xserver-common libglvnd0 libxcb-glx0 libxcb-shm0 libxxf86vm1 libpixman-1-0 libunwind8 libxfont2 \
      fontconfig fonts-dejavu-core fonts-inter fonts-noto-color-emoji \
      libnss3 libnspr4 libatk1.0-0t64 libatk-bridge2.0-0t64 libcups2t64 libdrm2 libxkbcommon0 \
      libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libasound2t64 libpango-1.0-0 libcairo2 \
      libx11-6 libxcb1 libxext6 libwayland-server0 \
      libfontconfig1 libx11-xcb1 libxaw7 libxcb-shape0 libxft2 libxi6 libxinerama1 libxkbfile1 libxmu6 \
      libxmuu1 libxtst6 libxv1 libxxf86dga1 libxt6t64 libxrender1 \
 && cd /tmp && apt-get download x11-utils xvfb libgl1 libglx0 libgbm1 \
 && dpkg --force-depends -i x11-utils_*.deb xvfb_*.deb libgl1_*.deb libglx0_*.deb libgbm1_*.deb \
 && rm -f /tmp/*.deb && rm -rf /var/lib/apt/lists/* /usr/share/doc /usr/share/man
COPY --from=build-media /opt/venv /opt/venv
COPY --from=build-media /ff/ffmpeg /ff/ffprobe /usr/local/bin/
COPY --from=build-media /ms-playwright /ms-playwright
COPY --from=build-media /opt/pocket-tts /opt/pocket-tts
COPY --from=build-media /opt/hf /opt/hf
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    STORYBOARD_TTS_BIN=/opt/pocket-tts/pocket-tts \
    STORYBOARD_TTS_HOME=/opt/hf
USER 10001
VOLUME ["/work"]
ENTRYPOINT ["llm-toolbox"]
