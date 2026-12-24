from __future__ import annotations

from collections.abc import Callable
from typing import cast

_Add = Callable[[str, str, str | None, str, str], None]

import collections
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

from ...types import JsonObject, JsonValue
from . import audio as _audio
from . import config
from . import cues as _cues
from . import voices as _voices
from .safety import safe_path
from .scan import contrast

TYPES = {"title", "bullets", "terminal", "image", "code"}
ASPECTS = {"16:9": (1920, 1080), "9:16": (1080, 1920)}
STAT = re.compile(r"\b\d[\d.,]*\s*(%|x|×|ms|k|M|\+)", re.IGNORECASE)  # noqa: RUF001
LANGS = {"pt-BR", "en"}
BEAT = re.compile(
    r"\s*\[beat\]\s*", re.IGNORECASE
)  # a script marker for a breath: a pause in the audio, never a spoken word
PAUSE_MAX_S = 2.0  # scene.pause_after_s
LEAD_MAX_S = 0.4  # scene.audio_lead_s (J/L-cut)
AUDIO_TAIL = 0.4  # silence after the spoken line: the scene never cuts on the last syllable
MAX_WPS = 3.2  # words per second a TTS voice comfortably fits in a scene
DENSE_LINE_CHARS = 60  # a captured terminal line wider than this is not read at a glance (any program, any shell)
MIN_HOLD_S = 4.0  # the last line of a recorded terminal must stay on screen this long
TTS_TOKEN = re.compile(
    r"\b(?:[A-Z]{2,}[A-Z0-9]*|[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+|[a-z]+[A-Z][A-Za-z0-9]*|[A-Za-z]+\d[A-Za-z0-9]*)\b"
)
# Symbols a voice cannot read back plainly: --flags, file:line, a/b, KEY=1 (never plain words).
TTS_SYMBOL = re.compile(r"(?<!\w)(?:--[A-Za-z][\w-]*|[A-Za-z0-9_]+[/:=][A-Za-z0-9_]+)(?!\w)")
ZOOM_RANGE = (1.0, 4.0)  # scene.zoom: 1 = the whole capture, more = crop in
THEME = {"bg": "#0f1115", "fg": "#f2f4f8", "accent": "#4cc2ff", "muted": "#8b93a1"}
# The director's vocabulary (spec.direction). Small on purpose: every value here has a reader.
# `role` is the arc beat: implication (the cost of the problem) and result (the proof, measured) were
# missing, so a problem scene had nowhere to land and every sales beat was called "value".
# `arc` is the template the beats follow; an unknown one only warns (a hand-written arc still renders).
DIRECTION_ENUMS = {
    "purpose": {"booth-loop", "feature-demo", "sales-video", "other"},
    "motion": {"still", "subtle", "lively"},
    "audio": {"voice", "music", "silent"},
    "role": {"hook", "problem", "implication", "reveal", "value", "proof", "result", "cta"},
    "arc": {"ad", "hero", "walkthrough", "booth-loop"},
    "align": {"left", "center"},
}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
WORDY = 18  # on-screen words per element before it is a paragraph; direction.pacing can lower it
CALLOUT_WORDS = 8  # a caption/bullet is a label, not a sentence: past this it stops being read (guides, not a study)
HOLD_MAX_S = 5.0  # a silent beat longer than this is dead air, unless the plan says it is a reveal
READ_WPS = 3.2  # words per second a viewer reads on screen: the pace a TTS voice fits (MAX_WPS), so a scene that passes `wps` is not flagged here
MONOTONE_TOL = 0.15  # three scenes of the same type within +-15% of each other read as a metronome
# Opening greetings, per spec.lang. A language without a list is not judged (never guess a language):
# the lint only looks at the first words of narration/title/heading/subtitle/caption, never at terminal
# lines or code, so "Hello world" printed by a demo does not fire.
GREETINGS = {
    "pt-BR": (
        "olá",
        "ola",
        "oi",
        "oie",
        "e aí",
        "e ai",
        "eai",
        "bem-vindo",
        "bem-vindos",
        "bem-vinda",
        "bem-vindas",
        "boas-vindas",
        "bom dia",
        "boa tarde",
        "boa noite",
        "fala pessoal",
        "fala galera",
    ),
    "en": (
        "hello",
        "hi",
        "hey",
        "hiya",
        "howdy",
        "greetings",
        "welcome",
        "good morning",
        "good afternoon",
        "good evening",
        "what's up",
    ),
}
_WORD = re.compile(r"[^\W\d_]+(?:[-'][^\W\d_]+)*")  # a word keeps its hyphen/apostrophe: "Hi-fi" is not "hi"
GREETING_WORDS = {lang: tuple(tuple(_WORD.findall(g.lower())) for g in gs) for lang, gs in GREETINGS.items()}
CONTRAST = {"fg": 4.5, "accent": 3.0}  # WCAG AA on body text / on a graphic accent
BOOTH_CONTRAST = 7.0  # a booth loop is read across a hall, from a screen nobody calibrated
DIRECTION_FIX = (
    'spec.direction = {"purpose": "feature-demo", "palette": {"bg": "#0f1115", "fg": "#f2f4f8", '
    '"accent": "#4cc2ff"}, "motion": "subtle", "scenes": {"hook": {"role": "hook", '
    '"align": "left", "narration": false}}}'
)
# spec.music levels: a bed sits well under the voice and drops further while someone speaks.
MUSIC_DEFAULTS = {"volume_db": -18.0, "duck": 12.0}

# Capture geometry per delivery format. The format is baked into the pixels, so a 16:9 video is
# assembled from 16:9 captures and a 9:16 video from portrait ones -- never from rescaled landscape.
# cols/rows/font are the *terminal* geometry: the grid aspect has to match the content box, or
# whatever the window is short of leaves black frame around a stamp of small text. Measured with
# xdotool in the image (font 22 = ~18x37 px cell, font 15 = ~13x25): 80x16 is 2.4:1 (content box
# 2.1:1 without a heading, 2.5:1 with one) and 44x28 is 0.83:1 (portrait content box 0.81:1), so
# _box_scale fills the width instead of being capped by the height.
FORMATS = {
    "16:9": {
        "viewport": {"width": 1440, "height": 810},
        "device_scale_factor": 1,
        "cols": 80,
        "rows": 16,
        "font": 22,
        "gui": "1280x720",
        "max_cols": 100,
    },
    "9:16": {
        "viewport": {"width": 540, "height": 960},
        "device_scale_factor": 2,
        "cols": 44,
        "rows": 28,
        "font": 15,
        "gui": "720x1280",
        "max_cols": 40,
    },
}
# What a portrait frame has no room for. Lossy, so reformat() reports every dropped line.
PORTRAIT = {"max_bullets": 4}


def plan(spec: JsonObject) -> JsonObject:
    """The director's per-scene plan (spec.direction.scenes), or {} -- never raises on a hand-written spec."""
    d = spec.get("direction")
    return (d.get("scenes") or {}) if isinstance(d, dict) and isinstance(d.get("scenes"), dict) else {}


def normalize(spec: JsonObject) -> JsonObject:
    s = json.loads(json.dumps(spec))
    s.setdefault("fps", 30)
    s.setdefault("aspect", "16:9")
    s.setdefault("transition_s", 0.5)
    d_raw = s.get("direction")
    d: JsonObject = d_raw if isinstance(d_raw, dict) else {}
    pal_raw = d.get("palette")
    pal: JsonObject = pal_raw if isinstance(pal_raw, dict) else {}
    # The director's palette seeds the theme; an explicit spec.theme still wins (old specs keep working).
    # A theme that is not an object (a string, a list) is left untouched: lint reports bad_theme instead of
    # normalize raising TypeError, which turned validate_spec into a traceback.
    th = s.get("theme")
    if isinstance(th, dict):
        s["theme"] = {**THEME, **pal, **th}
    elif th is None:
        s["theme"] = {**THEME, **pal}
    # "subtle" is the default so on-screen text stops growing once it has entered (it used to be the
    # lively linear scale for everyone); spec.motion overrides the direction, the direction overrides us.
    s["motion"] = s.get("motion") or d.get("motion") or "subtle"
    if isinstance(s.get("music"), dict):  # a track the music-search skill staged, plus the mix levels
        s["music"] = {"volume_db": MUSIC_DEFAULTS["volume_db"], "duck": MUSIC_DEFAULTS["duck"], **s["music"]}
    plan_ = plan(s)
    for sc in s.get("scenes", []):
        if sc.get("duration_s") == "auto":  # the voice sets the clock: timeline() stretches to the real audio
            n = len(_narration(sc).split())
            sc["duration_s"] = round(min(12.0, max(1.5, n / MAX_WPS)), 1)  # estimate until narrate() measures it
        sc.setdefault("duration_s", 3.0)
        p = plan_.get(sc.get("id"))
        p = p if isinstance(p, dict) else {}
        sc.setdefault("align", p.get("align") or ("center" if sc.get("type") == "title" else "left"))
    return cast("JsonObject", s)


def spec_hash(spec: JsonObject) -> str:
    return hashlib.sha256(json.dumps(normalize(spec), sort_keys=True).encode()).hexdigest()[:12]


def size(spec: JsonObject) -> tuple[int, int]:
    return ASPECTS[spec["aspect"]]


def fmt(aspect: str) -> JsonObject:
    if aspect not in FORMATS:
        msg = f"aspect must be one of {sorted(FORMATS)}"
        raise ValueError(msg)
    return FORMATS[aspect]


def audio_manifest(spec: JsonObject) -> JsonObject:
    """The narration manifest narrate() wrote for this spec, or {} when there is none."""
    p = config.WORK / "audio" / spec_hash(spec) / "manifest.json"
    try:
        return cast("JsonObject", json.loads(p.read_text()))
    except OSError, ValueError:
        return {}


def audio_digest(spec: JsonObject) -> str:
    """Digest of the WAVs the spec currently resolves against (the cache keys are text+voice+lang)."""
    keys = {sid: v.get("key") for sid, v in (audio_manifest(spec).get("scenes") or {}).items()}
    return hashlib.sha256(json.dumps(keys, sort_keys=True).encode()).hexdigest()[:12] if keys else ""


def resolved_hash(spec: JsonObject, stage: str = "") -> str:
    """
    spec_hash *plus* its narration *plus* the engine identity: new speech, a new TTS model or a
    template change (RENDER_VERSION) gives a new id, so stills and renders made for the old
    voice-over/template are never reused (either one changes the picture).

    `stage` separates a rough cut from the delivery (`stage="animatic"`): same spec, same voice, a
    different id, so an animatic MP4 and its receipt can never be mistaken for the final video. The
    default adds nothing to the string: the hash differs from a pre-AUDIO_VERSION one, but not from itself.
    """
    tag = f":{stage}" if stage else ""
    return hashlib.sha256(
        f"{spec_hash(spec)}:{audio_digest(spec)}:{config.RENDER_VERSION}:"
        f"{config.AUDIO_VERSION}:{config.model_id()}{tag}".encode()
    ).hexdigest()[:12]


def timeline(spec: JsonObject) -> JsonObject:
    """
    Single source of truth for scene frames; stills, render and verify all use it.

    A scene lasts at least as long as its narration plus AUDIO_TAIL, so speech is never cut off. It also
    pays for the transition it is overlapped by, so the *next* scene never starts before the line ends --
    except the last scene, which nothing follows: paying there only bought a second of silent tail.
    """
    fps = spec["fps"]
    audio = {sid: float(v.get("duration_s") or 0) for sid, v in (audio_manifest(spec).get("scenes") or {}).items()}
    t = round(spec["transition_s"] * fps)
    n = len(spec["scenes"])
    durs = [
        round(
            max(
                sc["duration_s"],
                audio.get(sc["id"], 0) + AUDIO_TAIL + _num(sc, "pause_after_s") + (t / fps if i < n - 1 else 0.0)
                if audio.get(sc["id"])
                else 0,
            )
            * fps
        )
        for i, sc in enumerate(spec["scenes"])
    ]
    t = max(0, min(t, min(durs) // 2 - 1)) if durs else 0
    out, start = [], 0
    for i, d in enumerate(durs):
        out.append({"id": spec["scenes"][i]["id"], "start": start, "dur": d})
        start += d - t
    total = out[-1]["start"] + out[-1]["dur"] if out else 0
    return {"fps": fps, "trans": t, "scenes": out, "frames": total}


def _texts(sc: JsonObject) -> list[str]:
    parts = [sc.get("title"), sc.get("subtitle"), sc.get("heading"), sc.get("caption"), *list(sc.get("items") or [])]
    return [p for p in parts if isinstance(p, str)]


def spoken_text(text: str) -> str:
    """The narration as it is read on screen and counted: `[beat]` markers removed."""
    return BEAT.sub(" ", text).strip()


def _num(sc: JsonObject, key: str) -> float:
    v = sc.get(key)
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else 0.0


def _narration(sc: JsonObject) -> str:
    return spoken_text(sc["narration"]) if isinstance(sc.get("narration"), str) else ""


def _spoken_tokens(text: str, sc: JsonObject) -> list[str]:
    """
    Tokens a TTS voice will mangle: acronyms, snake/camelCase and symbols (LD_PRELOAD, snake_case,
    camelCase, --flag, file:line) plus any identifier from the *code/terminal* the scene shows.

    Bullets are prose, not code: treating them as identifiers made `say_missing` warn about "the",
    "and" or "repo" in an ordinary sentence, so only the code and the captured lines are sources.
    """
    code = " ".join([str(sc.get("code") or ""), *(str(x) for x in (sc.get("lines") or []))])
    shown = {t for t in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", code) if len(t) > 2}  # noqa: PLR2004
    out = TTS_TOKEN.findall(text) + TTS_SYMBOL.findall(text)
    out += [t for t in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text) if t in shown and t not in out]
    return out


def _exists(path: str) -> bool:
    """A spec path is either absolute (a capture under /work) or repo-relative."""
    p = Path(path).expanduser()
    return (p if p.is_absolute() else config.REPO / p).is_file()


def _mid_frame(path: str, w: int = 96, h: int = 60) -> bytes | None:
    """
    One small gray frame from the middle of the clip: frame 0 of a recording is the blank
    pre-roll, so the first frame proves nothing about what the take ended up showing.
    """
    if not shutil.which("ffmpeg"):
        return None
    seek: list[str] = []
    if shutil.which("ffprobe"):
        try:
            r = subprocess.run(  # noqa: PLW1510, S603
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],  # noqa: S607
                capture_output=True,
                text=True,
                timeout=20,
            )
            dur = float(r.stdout.strip() or 0)
            seek = ["-ss", f"{dur / 2:.3f}"] if dur > 0.2 else []  # noqa: PLR2004
        except OSError, subprocess.SubprocessError, ValueError:
            seek = []
    try:
        rb = subprocess.run(  # noqa: PLW1510, S603
            [  # noqa: S607
                "ffmpeg",
                "-loglevel",
                "error",
                *seek,
                "-i",
                path,
                "-frames:v",
                "1",
                "-vf",
                f"scale={w}:{h},format=gray",
                "-f",
                "rawvideo",
                "-",
            ],
            capture_output=True,
            timeout=20,
        )
    except OSError, subprocess.SubprocessError:
        return None
    return rb.stdout if len(rb.stdout) >= w * h else None


def _ink_ratio(px: bytes) -> float:
    """
    Share of pixels that are not the dominant (background) colour: a '$ ' prompt on a black
    screen is a few pixels, so raw variance hides it while this does not.
    """
    if not px:
        return 0.0
    counts = collections.Counter(px)
    bg = counts.most_common(1)[0][0]
    return sum(n for v, n in counts.items() if abs(v - bg) > 8) / len(px)  # noqa: PLR2004


def _sparse(path: str) -> bool:
    """
    True for a near-empty capture: a screen with nothing but a background and a prompt proves
    nothing, whether it is black (nothing rendered) or white (blank page). Never raises, so lint
    stays cheap.
    """
    if not shutil.which("ffmpeg") or not _exists(path):
        return False
    px = _mid_frame(path)
    return px is not None and _ink_ratio(px) < 0.005  # a bare '$ ' measures ~0.1%, two real lines 5%  # noqa: PLR2004


def music_verdict(license: str) -> str:  # noqa: A002
    """
    Allow | attribution | deny, derived from the licence string alone (never from a passed-in field).

    A promo is published and commercial, and syncing is an adaptation: NC, ND and SA are always out.
    Everything that is not a known CC0 / public-domain / CC BY string is out too: an allow-list fails
    closed, a deny-list lets "All rights reserved" (or a bespoke EULA) through uncredited.
    """
    toks = set(re.split(r"[^a-z0-9]+", str(license or "").lower()))
    if toks & {"nc", "nd", "sa"}:  # CC BY-NC / -ND / -SA, however it is written
        return "deny"
    if "by" in toks:  # CC BY 4.0, or a licence URL carrying /by/
        return "attribution"
    if toks & {"cc0", "pdm", "pd", "publicdomain"} or {"public", "domain"} <= toks:
        return "allow"
    return "deny"  # unknown: never assume a licence the skill did not report


def has_license_url(music: JsonObject) -> bool:
    """A CC BY credit has to link the licence it grants: a bare "CC BY 4.0" is not an attribution."""
    if str(music.get("license_url") or "").strip().lower().startswith(("http://", "https://")):
        return True
    return bool(re.search(r"https?://", str(music.get("attribution") or "")))


def _lint_music(music: JsonValue, add: _Add) -> list[JsonObject]:
    """
    spec.music points at a track the music-search skill staged under /music (/work or /repo also
    resolve): a path that is not there would silently render a silent video, and a licence the promo
    cannot use (or a BY track with no credit) must never reach a published video.
    """
    if not isinstance(music, dict):
        add(
            "error",
            "bad_music",
            None,
            "music must be an object",
            'spec.music = {"path": "/music/<id>.mp3", "license": "CC0 1.0", "volume_db": -18, "duck": 12}',
        )
        return []
    p = music.get("path")
    roots = [config.MUSIC_DIR, config.WORK, config.REPO]
    try:
        ok = isinstance(p, str) and bool(p) and safe_path(p, roots).is_file()
    except PermissionError:
        ok = False
    if not ok:  # a typo, an unmounted /music, or a path outside the roots
        add(
            "error",
            "music_path_missing",
            None,
            f"music.path {p!r} is not a file under /music, /work or /repo",
            "stage the track with the music-search skill and use its /music/<id> path",
        )
    lic = music.get("license")
    if not isinstance(lic, str) or not lic.strip():
        add(
            "error",
            "music_license_missing",
            None,
            "music.license missing",
            'set the licence the music-search skill reported, e.g. "CC0 1.0" or "CC BY 4.0"',
        )
    elif music_verdict(lic) == "deny":
        add(
            "error",
            "music_license_incompatible",
            None,
            f"licence {lic!r} cannot be used in a promo",
            "use CC0 1.0, public domain or CC BY 4.0: NC/ND/SA are out (commercial, and syncing is an "
            "adaptation) and so is any string the skill did not report as one of those",
        )
    elif music_verdict(lic) == "attribution" and not str(music.get("attribution") or "").strip():
        add(
            "error",
            "music_license_missing",
            None,
            f"{lic} needs an attribution and music.attribution is empty",
            "paste the credit string the music-search skill returned (creator, licence link, changes line)",
        )
    elif music_verdict(lic) == "attribution" and not has_license_url(music):
        add(
            "error",
            "music_license_missing",
            None,
            f"{lic} needs a licence link and music.license_url is empty",
            "paste the licence URL the music-search skill returned (or put it inside the attribution)",
        )
    st = music.get("start_s")
    if st is not None and (
        isinstance(st, bool) or not isinstance(st, (int, float)) or not 0 <= st < 1e6  # noqa: PLR2004
    ):  # "abc" kills render, -5 empties the trim, nan poisons ffmpeg
        add(
            "error",
            "bad_music_start",
            None,
            f"start_s {st!r}",
            "use a number of seconds >= 0, as the music-search skill reported it",
        )
    vol = music.get("volume_db")
    lo, hi = config.MUSIC_VOLUME_DB
    if isinstance(vol, bool) or not isinstance(vol, (int, float)) or not (lo <= vol <= hi):
        add("error", "bad_music_volume", None, f"volume_db {vol!r}", f"use a number in {lo}..{hi}")
    duck = music.get("duck")
    lo, hi = config.MUSIC_DUCK_DB
    if isinstance(duck, bool) or not isinstance(duck, (int, float)) or not (lo <= duck <= hi):
        add("error", "bad_music_duck", None, f"duck {duck!r}", f"use a number of dB in {lo}..{hi}")
    return []


def _lint_focus_zoom(sc: JsonObject, sid: str, add: _Add) -> None:
    """
    scene.focus/zoom are fractions of the capture: out-of-range numbers silently crop the wrong
    part of the picture (or nothing at all), so they are rejected here instead of at render time.
    """
    fo = sc.get("focus")
    if fo is not None:
        ok = isinstance(fo, dict) and all(
            isinstance(fo.get(k), (int, float)) and not isinstance(fo.get(k), bool) for k in ("x", "y", "w", "h")
        )
        if not ok:
            add("error", "bad_focus", sid, f"focus {fo!r}", "focus is {x,y,w,h} fractions of the capture (0..1)")
        elif (
            not all(0.0 <= fo[k] <= 1.0 for k in ("x", "y", "w", "h"))
            or fo["w"] <= 0
            or fo["h"] <= 0
            or fo["x"] + fo["w"] > 1.0 + 1e-6
            or fo["y"] + fo["h"] > 1.0 + 1e-6
        ):
            add(
                "error",
                "bad_focus",
                sid,
                f"focus {fo!r} is not inside the capture",
                "use 0 <= x,y and w,h > 0 with x+w <= 1 and y+h <= 1 (the focus capture_web returns)",
            )
    z = sc.get("zoom", 1.6)
    lo, hi = ZOOM_RANGE
    if isinstance(z, bool) or not isinstance(z, (int, float)) or not (lo <= z <= hi):
        add("error", "bad_zoom", sid, f"zoom {z!r}", f"use a number in {lo}..{hi} (1 = the whole capture)")


def _lint_pauses(sc: JsonObject, sid: str, add: _Add) -> None:
    for key, hi in (("pause_after_s", PAUSE_MAX_S), ("audio_lead_s", LEAD_MAX_S)):
        v = sc.get(key)
        if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not (0 <= v <= hi)):
            add("error", "bad_pause", sid, f"{key} {v!r}", f"use a number of seconds in 0..{hi:g}")
    # A pause is measured from the line: with no narration the scene has no speech to breathe around, so
    # the number is dead weight (it only ever applies to a line, and there is none to apply it to).
    unused = [k for k in ("pause_after_s", "audio_lead_s") if _num(sc, k) > 0]
    if unused and not _narration(sc):
        add(
            "warn",
            "pause_ignored",
            sid,
            f"{' and '.join(unused)} set but the scene has no narration",
            "write scene.narration (the pause hangs off the end of the line) or drop the pause",
        )


def _lint_beat_edge(sc: JsonObject, sid: str, add: _Add) -> None:
    """
    tts.synthesize splits the line on [beat] and drops the empty parts, so a marker at the very start
    or end synthesises nothing: the breath the writer asked for is silently lost.
    """
    narr_raw = sc.get("narration")
    text: str = narr_raw if isinstance(narr_raw, str) else ""
    if not text.strip():
        return
    head = BEAT.match(text) is not None
    if head or re.search(r"\[beat\]\s*$", text, re.IGNORECASE):
        add(
            "warn",
            "beat_at_edge",
            sid,
            f"the narration {'opens' if head else 'ends'} with a [beat] and the pause is dropped",
            "a [beat] needs a word on both sides: use scene.audio_lead_s (before the line) or "
            "scene.pause_after_s (after it) for a pause at the edge",
        )


def _lint_sfx(
    sc: JsonObject, sid: str, add: _Add, dur: float | None = None, unmatched: set[int] | tuple[int, ...] = ()
) -> None:
    """
    `dur` is the scene's timeline duration (the voice stretches the scene) when the timeline is
    readable; the authored duration_s is the fallback. `unmatched` are the cue indices cue_unmatched
    already reported: the effect sitting on one of them is a consequence, not a second finding.
    """
    from . import sfx as _sfx  # noqa: PLC0415

    ev = sc.get("sfx")
    if ev is None:
        return
    if not isinstance(ev, list):
        add("error", "bad_sfx", sid, "sfx is not a list", 'use [{"at": 1.2, "kind": "tick", "gain_db": -14}]')
        return
    if not (isinstance(dur, (int, float)) and not isinstance(dur, bool) and dur > 0):
        dur = cast("float | None", sc.get("duration_s"))
    cs_raw = sc.get("cues")
    cs: list[JsonValue] = cs_raw if isinstance(cs_raw, list) else []
    for e in ev:
        at = e.get("at") if isinstance(e, dict) else None
        n = _sfx.cue_index(at)
        at_ok = (isinstance(at, (int, float)) and not isinstance(at, bool) and 0 <= at < 3600) or n is not None  # noqa: PLR2004
        has_path = isinstance(e, dict) and e.get("path") is not None
        if not (isinstance(e, dict) and at_ok and (has_path or e.get("kind") in _sfx.KINDS)):
            add(
                "error",
                "bad_sfx",
                sid,
                f"bad sfx entry {e!r}",
                f'kind in {list(_sfx.KINDS)} or a staged path, at = seconds from scene start or "cue:N"',
            )
            continue
        g = e.get("gain_db")
        if g is not None and not (isinstance(g, (int, float)) and not isinstance(g, bool) and -40 <= g <= 0):  # noqa: PLR2004
            add("error", "bad_sfx", sid, f"gain_db {g!r}", "gain_db is a number in -40..0 (default -14)")
        if n is not None:
            if n >= len(cs) or not isinstance(cs[n], dict):
                add(
                    "error",
                    "bad_sfx",
                    sid,
                    f"at {at!r} but the scene has {len(cs)} cues",
                    "point at an index of scene.cues",
                )
            elif n not in unmatched:
                add(
                    "warn",
                    "sfx_cue_unmatched",
                    sid,
                    f"{at}: its phrase is not said exactly once",
                    "this effect will not play; fix the cue phrase",
                )
        elif (
            isinstance(dur, (int, float))
            and not isinstance(dur, bool)
            and isinstance(at, (int, float))
            and not isinstance(at, bool)
            and at >= dur
        ):
            add(
                "warn",
                "sfx_past_scene",
                sid,
                f"at {at:g}s is past the scene's {dur:.1f}s end",
                "keep at below the scene's end (a voiced scene stretches to its line): an effect at/after "
                "the end is dropped, not played",
            )
        if has_path:
            if _sfx.library_file(e) is None:
                add(
                    "error",
                    "sfx_path_missing",
                    sid,
                    f"sfx path {e.get('path')!r} is not a file under /sfx",
                    "stage it with music-search --kind sfx and use its /sfx/<id> path",
                )
            if _sfx.verdict(e.get("license")) != "allow":
                add(
                    "error",
                    "sfx_license_incompatible",
                    sid,
                    f"sfx licence {e.get('license')!r}",
                    "library effects must be CC0 / public domain; copy the licence music-search reported",
                )
    if (
        isinstance(dur, (int, float))
        and not isinstance(dur, bool)
        and dur > 0
        and len(ev) > max(1, dur / _sfx.DENSITY_S)
    ):
        add(
            "warn",
            "sfx_density",
            sid,
            f"{len(ev)} effects in {dur:g}s",
            "one effect per 2 s at most; silence is also a choice",
        )


def _lint_sfx_stem(spec: JsonObject, add: _Add) -> None:
    """
    scene.sfx needs a mix to sit on: audio.build returns None with no voice and no bed, so the effects
    (and the work of placing them) would render silent.
    """
    au = spec.get("audio")
    scenes = [sc for sc in spec["scenes"] if isinstance(sc, dict)]
    if not any(sc.get("sfx") for sc in scenes) or (isinstance(au, dict) and au.get("sfx") is False):
        return
    if any(_narration(sc) for sc in scenes) or _audio.bed(spec):
        return
    add(
        "warn",
        "sfx_without_audio",
        None,
        "scene.sfx are set but nothing would play them: no scene narrates and there is no music bed",
        "write the narration, stage a track in spec.music (music-search), or set audio.sfx = false to drop the effects",
    )


def _lint_cues(sc: JsonObject, sid: str, add: _Add) -> set[int]:
    """
    scene.cues = [{"on": "phrase said once", "item": 0, "lead_ms": 120}]: the bullet (or terminal
    line) `item` appears when the voice reaches `on`. A phrase that is missing or said twice cannot be
    placed, so that item keeps its fixed delay. Returns the cue indices cue_unmatched reported, so the
    sfx lint does not repeat the same finding for an effect aimed at one of them.
    """
    cs = sc.get("cues")
    if cs is None:
        return set()
    ty = sc.get("type")
    if not isinstance(cs, list):
        add("error", "bad_cue", sid, f"cues {cs!r}", 'cues = [{"on": "phrase", "item": 0}]')
        return set()
    n = len(sc.get("items") or []) if ty == "bullets" else len(sc.get("lines") or []) if ty == "terminal" else 0
    if cs and ty not in ("bullets", "terminal"):
        add(
            "warn",
            "cue_target",
            sid,
            f"cues only move bullets and terminal lines, not a {ty} scene",
            "drop the cues or use a bullets scene",
        )
    spoken = [{"w": w} for w in _narration(sc).split()]
    unmatched = set()
    for i, c in enumerate(cs):
        ok = (
            isinstance(c, dict)
            and isinstance(c.get("on"), str)
            and c["on"].strip()
            and isinstance(c.get("item"), int)
            and not isinstance(c["item"], bool)
            and c["item"] >= 0
        )
        lead = c.get("lead_ms", 0) if isinstance(c, dict) else 0
        if not ok or isinstance(lead, bool) or not isinstance(lead, (int, float)) or not (-500 <= lead <= 1000):  # noqa: PLR2004
            add(
                "error",
                "bad_cue",
                sid,
                f"cues[{i}] {c!r}",
                'use {"on": "phrase", "item": 0, "lead_ms": 120} with lead_ms in -500..1000',
            )
            continue
        if ty in ("bullets", "terminal") and c["item"] >= n:
            add(
                "error",
                "bad_cue",
                sid,
                f"cues[{i}].item {c['item']} but the scene has {n} items",
                "use an index that exists",
            )
        hits = len(_cues.find(spoken, c["on"]))
        if hits != 1:
            unmatched.add(i)
            add(
                "warn",
                "cue_unmatched",
                sid,
                f"cues[{i}].on {c['on']!r} is " + ("not in the narration" if not hits else f"said {hits} times"),
                "quote a phrase the narration says exactly once (a longer one if it repeats)",
            )
    return unmatched


def _hold_gap(sc: JsonObject) -> float | None:
    """
    Seconds between the end of typing in the recorded take and the end of the scene, or None when
    the capture did not record when typing stopped (an older take).
    """
    cid, _ = _capture_of(sc)
    if not cid:
        return None
    m = capture_meta(cid)
    end = m.get("typing_end_s")
    return float(end) if isinstance(end, (int, float)) and not isinstance(end, bool) else None


def _lint_palette(d: JsonObject, spec: JsonObject, add: _Add) -> None:
    """
    Contrast of the *effective* theme (a direction palette, an explicit spec.theme, or both), because
    those are the colours the render writes to pixels. A palette the user chose only warns: it is their
    brand, not our defect -- and so does a spec with no brief at all. A booth loop is read across a
    hall, so its body text needs 7:1.
    """
    th = spec["theme"]
    if not isinstance(th, dict):  # a theme lint already rejected: there are no colours to measure
        return
    sev = "warn" if not d or str(d.get("palette_source") or "").strip().lower().startswith("user") else "error"
    bars = {**CONTRAST, **({"fg": BOOTH_CONTRAST} if d.get("purpose") == "booth-loop" else {})}
    for key, bar in bars.items():
        try:
            got = contrast(th["bg"], th.get(key) or th["fg"])
        except KeyError, ValueError:  # a hand-written non-hex colour: bad_direction already flagged it
            continue
        if got < bar:
            add(
                sev,
                "palette_contrast",
                None,
                f"contrast({key},bg) is {got:.1f}:1, under {bar}:1",
                "pick a pair that reads on a phone, in a hall, on an uncalibrated TV",
            )


def _lint_direction(spec: JsonObject, add: _Add) -> JsonObject:
    """
    The director's brief (spec.direction): vocabulary, palette and the per-scene plan.

    The plan is best effort -- a 4b cut or a `reframe` clone can leave scene ids behind, and that is a
    warning, never a block -- so this reports {plan, max_words} for the scene loop instead of rejecting.
    """
    d = spec.get("direction")
    if not isinstance(d, dict) or not d:  # an absent or empty brief is no brief at all
        if d is None or isinstance(d, dict):
            add(
                "warn",
                "no_direction",
                None,
                "no spec.direction: the purpose, palette and per-scene intent are unstated",
                "run the director step and put its brief in spec.direction (see skills/storyboard-video)",
            )
        else:
            add("error", "bad_direction", None, f"direction {d!r} is not an object", DIRECTION_FIX)
        _lint_palette({}, spec, add)  # the theme still reaches the pixels, whoever wrote it
        return {"plan": {}, "max_words": WORDY}
    for key in ("purpose", "motion", "audio"):
        v = d.get(key)
        if v is not None and v not in DIRECTION_ENUMS[key]:
            add("error", "bad_direction", None, f"direction.{key} {v!r}", f"use one of {sorted(DIRECTION_ENUMS[key])}")
    for key in ("tone", "palette_source"):
        v = d.get(key)
        if v is not None and not isinstance(v, str):
            add("error", "bad_direction", None, f"direction.{key} {v!r}", f"{key} is one short phrase")
    pal = d.get("palette")
    if pal is not None and (not isinstance(pal, dict) or not pal or not all(HEX.match(str(v)) for v in pal.values())):
        add(
            "error",
            "bad_direction",
            None,
            f"direction.palette {pal!r}",
            'palette is {"bg": "#rrggbb", "fg": "#rrggbb", "accent": "#rrggbb", "muted": "#rrggbb"}',
        )
    _lint_palette(d, spec, add)  # always: the effective theme is what gets painted, palette or not
    max_words = WORDY
    pac = d.get("pacing")
    if pac is not None:
        n = pac.get("max_words_card") if isinstance(pac, dict) else None
        if isinstance(n, int) and not isinstance(n, bool) and 2 <= n <= WORDY:  # noqa: PLR2004
            max_words = n
        else:
            add(
                "error",
                "bad_direction",
                None,
                f"direction.pacing {pac!r}",
                f"max_words_card is a whole number in 2..{WORDY}",
            )
    for key, what in (("research", "[{url, take}]"), ("must_avoid", '["thanks for watching"]')):
        if d.get(key) is not None and not isinstance(d[key], list):
            add("error", "bad_direction", None, f"direction.{key} is not a list", f"{key} = {what}")
    br = d.get("brief")
    if br is not None:  # the interview answers; a number or a nested object is a brief nobody wrote
        if not isinstance(br, dict):
            add(
                "error",
                "bad_direction",
                None,
                f"direction.brief {br!r} is not an object",
                'brief = {"audience": "…", "pain": "…", "promise": "…", "cta": "…", "placement": "ad"}',
            )
        else:
            bad = sorted(
                k
                for k, v in br.items()
                if not isinstance(v, str) and not (isinstance(v, list) and all(isinstance(x, str) for x in v))
            )
            if bad:
                add(
                    "error",
                    "bad_direction",
                    None,
                    f"direction.brief values are not text: {bad}",
                    "every brief field is a sentence from the interview (or a list of them), never a number/object",
                )
    arc = d.get("arc")
    if arc is not None:
        if not isinstance(arc, str):  # a list or a number is a type error: nobody meant that
            add(
                "error",
                "bad_direction",
                None,
                f"direction.arc {arc!r} is not a string",
                f"use one of {sorted(DIRECTION_ENUMS['arc'])}, or leave arc out",
            )
        elif arc.strip() and arc not in DIRECTION_ENUMS["arc"]:
            # A template we do not know still renders; the arc lints read the roles, not the label.
            add(
                "warn",
                "arc_unknown",
                None,
                f"direction.arc {arc!r} is not a known template",
                f"use one of {sorted(DIRECTION_ENUMS['arc'])}, or leave arc out and keep the roles",
            )
    pl = plan(spec)
    for sid, p in pl.items():
        if not isinstance(p, dict):
            add(
                "error",
                "bad_direction",
                sid,
                f"direction.scenes[{sid!r}] is not an object",
                'a scene plan is {"role": "value", "text": "…", "align": "left", "narration": true}',
            )
            continue
        for key in ("role", "align"):
            if p.get(key) is not None and p.get(key) not in DIRECTION_ENUMS[key]:
                add(
                    "error", "bad_direction", sid, f"{key} {p.get(key)!r}", f"use one of {sorted(DIRECTION_ENUMS[key])}"
                )
    return {"plan": pl, "max_words": max_words}


def _durations(spec: JsonObject) -> JsonObject:
    """
    Seconds each scene actually stays on screen (the voice is the clock), or {} when the timeline
    cannot be read: a lint must never explode over a hand-written spec.
    """
    try:
        return {x["id"]: x["dur"] / spec["fps"] for x in timeline(spec)["scenes"]}
    except KeyError, TypeError, ValueError, IndexError, ZeroDivisionError, OverflowError:
        return {}


def _greeting(text: str, lang: str) -> str | None:
    """
    The greeting a line opens with (in the first words), or None. A language with no greeting list
    is skipped instead of guessed, and only the opening counts: "the problem? olá" is not a greeting.
    """
    words = [w.lower() for w in _WORD.findall(text)][:4]
    for g in GREETING_WORDS.get(lang, ()):
        if g and words[: len(g)] == list(g):
            return " ".join(g)
    return None


def _lint_narrative(spec: JsonObject, d: JsonObject, plan_: JsonObject, add: _Add) -> None:
    """
    Narrative and density lints: the arc has the beats its story needs, the hook is the opening and
    keeps its promise, and nothing stays on screen longer (or is read faster) than a viewer can take.

    Every one is a `warn` with a `fix`: a lint points at the problem, the editor decides the words, and
    no warn ever blocks a render. They only run when a direction exists (and the arc/hook ones need
    direction.scenes with roles), so a spec with no direction keeps exactly the findings it had.
    """
    order = [sc.get("id") for sc in spec["scenes"]]
    roles: dict[object, str] = {
        sid: cast("str", p.get("role")) for sid, p in plan_.items() if isinstance(p, dict) and sid in order
    }
    durs = _durations(spec)
    hooks = [i for i, sid in enumerate(order) if roles.get(sid) == "hook"]
    if roles:  # the plan names beats: only then is there an arc to judge
        need = ["hook", "cta"] + (["problem"] if d.get("purpose") in ("sales-video", "feature-demo") else [])
        missing = [r for r in need if r not in set(roles.values())]
        if missing:
            add(
                "warn",
                "arc_missing_beat",
                None,
                f"the arc has no {' or '.join(missing)} beat",
                f"add a scene whose plan role is '{missing[0]}' (the arc is {sorted(set(roles.values()))}): "
                "a 'hook' opens, a 'cta' closes, and a sales/demo arc owes the viewer a 'problem'",
            )
        if hooks and hooks[0] != 0:
            add(
                "warn",
                "hook_not_first",
                order[hooks[0]],
                f"the hook is scene {hooks[0] + 1} of {len(order)}, not the first",
                "move the hook scene to the top: the first seconds decide whether anyone watches the rest",
            )
        if hooks:
            after = {roles.get(sid) for sid in order[hooks[0] + 1 :]}
            if not after & {"proof", "value", "result", "reveal"}:
                add(
                    "warn",
                    "hook_promise_unkept",
                    order[hooks[0]],
                    "the hook promises something and no later scene proves or delivers it",
                    "add a 'proof' (evidence on screen), 'result' (the measured outcome), 'reveal' or 'value' scene "
                    "after the hook, or promise something the video does show",
                )
    lang_raw = spec.get("lang")
    lang = lang_raw if isinstance(lang_raw, str) else ""
    first = spec["scenes"][0]
    for field in ("narration", "title", "heading", "subtitle", "caption"):
        v = _narration(first) if field == "narration" else first.get(field)
        if not isinstance(v, str) or not v.strip():
            continue
        g = _greeting(v, lang)
        if g:  # the first frame spends its few seconds on the brand instead of on the viewer's problem
            add(
                "warn",
                "hook_brand_first",
                first.get("id"),
                f"the video opens with a greeting ('{g}')",
                "cut the greeting and open with the hook (the pain in one sentence); the brand belongs in the cta",
            )
            break
    for sc in spec["scenes"]:
        sid, ty = sc.get("id"), sc.get("type")
        dur = durs.get(sid) or float(sc.get("duration_s") or 0)
        narr = _narration(sc).strip()
        # A terminal take has its own rule (MIN_HOLD_S) and a clip moves on its own; a still with nobody
        # talking is what dies on screen, unless the plan calls it a reveal and holds it on purpose.
        if not narr and ty != "terminal" and not sc.get("video") and roles.get(sid) != "reveal" and dur > HOLD_MAX_S:
            add(
                "warn",
                "hold_too_long",
                sid,
                f"{dur:.1f}s with nothing said and no reveal beat",
                f"cut the scene to <= {HOLD_MAX_S:g}s, write the line, or plan role 'reveal' if the hold is the point",
            )
        callouts = [("caption", sc.get("caption"))]
        callouts += [(f"items[{i}]", x) for i, x in enumerate(sc.get("items") or [])]
        for where, text in callouts:
            if isinstance(text, str) and len(text.split()) > CALLOUT_WORDS:
                add(
                    "warn",
                    "callout_too_long",
                    sid,
                    f"{where} has {len(text.split())} words (a callout is read at a glance, limit "
                    f"{CALLOUT_WORDS}): '{text[:40]}'",
                    f"cut {where} to <= {CALLOUT_WORDS} words and move the rest to the narration or a second scene",
                )
        words = sum(len(t.split()) for t in _texts(sc))
        if words and dur > 0 and words / dur > READ_WPS:
            add(
                "warn",
                "silent_unreadable",
                sid,
                f"{words} words on screen for {dur:.1f}s ({words / dur:.1f}/s): nobody reads it in time",
                f"cut it to ~{int(dur * READ_WPS)} words, or hold the scene longer (the voice sets the clock)",
            )
    run, prev = 1, None  # three scenes of one type at one duration is a metronome, not pacing
    for sc in spec["scenes"]:
        sid, ty = sc.get("id"), sc.get("type")
        dur = durs.get(sid) or float(sc.get("duration_s") or 0)
        run = run + 1 if prev and ty == prev[0] and abs(dur - prev[1]) <= MONOTONE_TOL * max(dur, prev[1]) else 1
        prev = (ty, dur)
        if run == 3:  # noqa: PLR2004
            add(
                "warn",
                "monotone_pace",
                sid,
                f"three {ty} scenes in a row of ~{dur:.1f}s each",
                "break the metronome: change the scene type, or move a duration by more than 15%",
            )
            run = 1


def lint(spec: JsonObject) -> list[JsonObject]:
    f: list[JsonObject] = []

    def add(sev: str, code: str, scene: str | None, msg: str, fix: str) -> None:
        f.append({"severity": sev, "code": code, "scene": scene, "message": msg, "fix": fix})

    if not isinstance(spec.get("scenes"), list) or not spec["scenes"]:
        add("error", "no_scenes", None, "spec has no scenes", "add at least one scene")
        return f
    if spec["aspect"] not in ASPECTS:
        add("error", "bad_aspect", None, f"aspect {spec['aspect']}", "use 16:9 or 9:16")
    if not (10 <= spec["fps"] <= 60):  # noqa: PLR2004
        add("error", "bad_fps", None, f"fps {spec['fps']}", "use 10..60")
    lang = spec.get("lang")
    if lang is not None and lang not in LANGS:
        add("error", "bad_lang", None, f"lang {lang!r}", f"use one of {sorted(LANGS)}")
    if "say" in spec and not isinstance(spec["say"], dict):
        add(
            "error",
            "bad_say",
            None,
            "say must be a {written: spoken} object",
            'spec.say = {"LD_PRELOAD": "el di preload"}',
        )
    for where, o in [(None, spec)] + [(sc.get("id"), sc) for sc in spec["scenes"] if isinstance(sc, dict)]:
        if o.get("voice") is not None and not (
            isinstance(o["voice"], str) and o["voice"] in _voices.names(lang if lang in _voices.LANG_TAG else None)
        ):
            add(
                "error",
                "bad_voice",
                where,
                f"voice {o['voice']!r} is not a Pocket TTS catalogue voice for lang {lang!r}",
                f"use one of {_voices.names(lang if lang in _voices.LANG_TAG else None)} (suggest_voices ranks them)",
            )
        if "speed" in o:
            add(
                "error",
                "speed_unsupported",
                where,
                "speed is not supported: Pocket TTS has no speed control",
                "remove it; the voice sets the pace (suggest_voices pace=slow|normal|fast)",
            )
    if not lang and any(_narration(sc) for sc in spec["scenes"] if isinstance(sc, dict)):
        add("error", "missing_lang", None, "narration without spec.lang", "set lang to pt-BR or en")
    say_raw = spec.get("say")
    say: JsonObject = say_raw if isinstance(say_raw, dict) else {}
    try:
        _audio.target_lufs(spec)
    except ValueError as e:
        add("error", "bad_audio", None, str(e), 'audio = {"target_lufs": -14} (range -24..-12)')
    if spec.get("music") is not None:
        f += _lint_music(spec.get("music"), add)
    if spec.get("motion") not in DIRECTION_ENUMS["motion"]:
        add(
            "error",
            "bad_direction",
            None,
            f"motion {spec.get('motion')!r}",
            f"use one of {sorted(DIRECTION_ENUMS['motion'])}",
        )
    th = spec["theme"]
    if not isinstance(th, dict):  # a string/list theme reaches build_html as a TypeError: reject it here
        add(
            "error",
            "bad_theme",
            None,
            f"theme {th!r}",
            'theme is {"bg": "#rrggbb", "fg": "#rrggbb", "accent": "#rrggbb", "muted": "#rrggbb"}',
        )
    else:
        for k, v in th.items():  # colours the render derives from: fail here, not inside build_html
            if not HEX.match(str(v)):
                add("error", "bad_theme", None, f"theme.{k} {v!r}", "use #rrggbb for every theme colour")
    dl = _lint_direction(spec, add)
    d_plan, max_words = dl["plan"], dl["max_words"]
    durs = _durations(spec)  # the scene on screen as long as its voice needs, not as long as the spec says
    seen = set()
    for sc in spec["scenes"]:
        sid = sc.get("id")
        if not sid or sid in seen:
            add("error", "bad_id", sid, "missing or duplicate scene id", "give each scene a unique id")
        seen.add(sid)
        ty = sc.get("type")
        if ty not in TYPES:
            add("error", "bad_type", sid, f"type {ty}", f"use one of {sorted(TYPES)}")
            continue
        if not (1.5 <= sc["duration_s"] <= 12):  # noqa: PLR2004
            add("error", "duration", sid, f"{sc['duration_s']}s", "use 1.5..12 s")
        it = sc.get("intent")
        strict = isinstance((spec.get("direction") or {}), dict) and (spec.get("direction") or {}).get("strict_intent")
        if it is not None and not (
            isinstance(it, dict) and all(isinstance(it.get(k), str) and it[k].strip() for k in ("sees", "understands"))
        ):
            add(
                "error",
                "bad_intent",
                sid,
                f"intent {it!r}",
                'intent = {"sees": "what is on screen", "understands": "what the viewer should take away"}',
            )
        elif it is None and strict:
            add(
                "error",
                "missing_intent",
                sid,
                "direction.strict_intent is on and this scene has no intent",
                'add scene.intent = {"sees": ..., "understands": ...}',
            )
        need = {
            "title": ["title"],
            "bullets": ["heading", "items"],
            "terminal": [],
            "image": ["image"],
            "code": ["code", "source"],
        }[ty]
        if ty == "image" and sc.get("video"):
            need = []  # a clip stands in for the still
        for k in need:
            if not sc.get(k):
                add("error", "missing_field", sid, f"{ty} needs '{k}'", f"set {k}")
        if ty == "bullets" and len(sc.get("items") or []) > 5:  # noqa: PLR2004
            add("error", "too_many_items", sid, "more than 5 bullets", "split the scene")
        if ty == "terminal":
            wide = [l for l in (sc.get("lines") or []) if isinstance(l, str) and len(l) > DENSE_LINE_CHARS]  # noqa: E741
            if wide:
                add(
                    "warn",
                    "dense_capture",
                    sid,
                    f"{len(wide)} terminal line(s) over {DENSE_LINE_CHARS} chars: '{wide[0][:40]}...'",
                    "show one short labelled result per line: capture a small script that prints just what the viewer needs",
                )
            n = len(sc.get("lines") or [])
            if not n and not sc.get("capture_id") and not sc.get("video"):
                add(
                    "error",
                    "missing_field",
                    sid,
                    "terminal needs 'lines', 'capture_id' or 'video'",
                    "run capture_terminal or capture_terminal_session",
                )
            if n > 18:  # noqa: PLR2004
                add("error", "too_many_lines", sid, f"{n} lines", "max 18; trim the capture")
        for key in ("image", "video", "poster"):
            p = sc.get(key)
            if not isinstance(p, str):
                continue
            if not _exists(p):  # without this a typo only explodes later, inside stills/render
                add(
                    "error",
                    "missing_file",
                    sid,
                    f"{key} path does not exist: {p}",
                    "re-run the capture (or fix the path); relative paths are resolved against the repo",
                )
            elif _sparse(p):
                add(
                    "warn",
                    "sparse_capture",
                    sid,
                    f"{key} looks near-empty (a blank, single-colour screen)",
                    "re-run the capture; check the command really printed something",
                )
        if ty == "image":
            _lint_focus_zoom(sc, sid, add)
        unmatched = _lint_cues(sc, sid, add)
        _lint_pauses(sc, sid, add)
        _lint_beat_edge(sc, sid, add)
        _lint_sfx(sc, sid, add, durs.get(sid), unmatched)
        if ty == "code" and len((sc.get("code") or "").splitlines()) > 18:  # noqa: PLR2004
            add("error", "too_many_lines", sid, "code longer than 18 lines", "extract fewer lines")
        for t in _texts(sc):
            if len(t.split()) > max_words:
                add("warn", "wordy", sid, f"{len(t.split())} words", f"keep on-screen text under {max_words} words")
        if ty == "terminal" and (sc.get("video") or sc.get("capture_id")):
            end = _hold_gap(sc)
            if end is not None:
                dur = durs.get(sid, float(sc["duration_s"]))
                if dur < end + MIN_HOLD_S - 1e-6:
                    add(
                        "warn",
                        "short_hold",
                        sid,
                        f"the scene is {dur:g}s but the take stops typing at {end:g}s: the final output stays "
                        f"visible only {dur - end:g}s",
                        f"set duration_s >= {end + MIN_HOLD_S:.1f} so the result is on screen for >= {MIN_HOLD_S:g}s",
                    )
        narr = _narration(sc)
        for t in [*_texts(sc), sc.get("evidence_caption")]:
            if isinstance(t, str) and re.search(r"(?<![\w.])/(work|repo|tmp)/", t):
                add(
                    "warn",
                    "container_path",
                    sid,
                    f"on-screen text shows a container path: '{t[:40]}'",
                    "show a repo-relative path or drop it: viewers cannot use /work or /repo",
                )
        if re.search(r"(?<![\w.])/(work|repo|tmp)/", narr):  # a spoken path is as useless as a printed one
            add(
                "warn",
                "container_path",
                sid,
                f"the narration speaks a container path: '{narr[:40]}'",
                "say the command the viewer can run, not the container's path",
            )
        for t in [*_texts(sc), narr]:  # a spoken number is a claim too: it needs the same evidence
            if t and STAT.search(t) and not sc.get("evidence"):
                add(
                    "error",
                    "uncited_stat",
                    sid,
                    f"number claim in '{t[:40]}'",
                    "add scene.evidence = 'file:line' proving it, or remove the number",
                )
        ev = sc.get("evidence")
        if ev:  # junk evidence used to switch uncited_stat off; the claim needs a file and a line
            m = re.fullmatch(r"(.+?):(\d+)(?:-(\d+))?", ev.strip()) if isinstance(ev, str) else None
            if not m:
                add(
                    "error",
                    "bad_evidence",
                    sid,
                    f"evidence {ev!r} is not file:line",
                    "evidence is 'README.md:12' or 'leak.c:3-9': the file and the line that prove the claim",
                )
            elif not _exists(m.group(1)):
                add(
                    "error",
                    "bad_evidence",
                    sid,
                    f"evidence names a file that does not exist: {m.group(1)}",
                    "point evidence at a file that exists (repo-relative or absolute) and re-check the line",
                )
        if narr.strip():
            wps = len(narr.split()) / max(float(sc["duration_s"]), 0.1)
            if wps > MAX_WPS:
                add(
                    "warn",
                    "narration_pace",
                    sid,
                    f"{len(narr.split())} words in {sc['duration_s']}s ({wps:.1f}/s)",
                    f"shorten the line or raise duration_s: speech fits ~{MAX_WPS}/s (the scene stretches to the audio, but a 12s+ scene reads as a stall)",
                )
            for k, v in say.items():
                if not isinstance(v, str) or not v or str(k).lower() == v.lower():
                    continue
                if re.search(rf"(?<!\w){re.escape(v)}(?!\w)", narr, re.IGNORECASE):  # 'ex' is not in 'next'
                    add(
                        "error",
                        "phonetic_in_narration",
                        sid,
                        f"narration contains the spoken form '{v}'",
                        f"write '{k}' in scene.narration and keep '{v}' only in spec.say: captions show the narration text",
                    )
            for tok in _spoken_tokens(narr, sc):
                if tok not in say:  # tts.pronounce matches the key exactly, so the lint must too
                    add(
                        "warn",
                        "say_missing",
                        sid,
                        f"'{tok}' will be read by the TTS engine",
                        f"add spec.say['{tok}'] = '<how to say it>' (e.g. 'L D preload'), spelled exactly as the token",
                    )
    _lint_sfx_stem(spec, add)
    # Plan vs spec. Only a direction that names scenes is checked against the timeline, and a gap in the
    # plan is a warning: 4b cuts and reframe() clones change the scenes, the director catches up after.
    if d_plan:
        ids = {sc.get("id") for sc in spec["scenes"]}
        for sc in spec["scenes"]:
            sid, p = sc.get("id"), d_plan.get(sc.get("id"))
            if not isinstance(p, dict):
                add(
                    "warn",
                    "no_role",
                    sid,
                    f"scene {sid!r} is not in direction.scenes",
                    "give it a role/align/narration in the plan, or let the director re-read the timeline",
                )
                continue
            if p.get("narration") is False and _narration(sc).strip():
                add(
                    "error",
                    "narration_off_plan",
                    sid,
                    "the plan says narration:false but the scene narrates",
                    "drop scene.narration (it was planned as visual-only) or flip the plan",
                )
            elif p.get("narration") is True and not _narration(sc).strip():
                add(
                    "warn",
                    "narration_off_plan",
                    sid,
                    "the plan narrates this scene but scene.narration is empty",
                    "write the line, or set narration:false in the plan",
                )
        for sid in d_plan:
            if sid not in ids:
                add(
                    "warn",
                    "scene_unused",
                    sid,
                    f"direction.scenes[{sid!r}] has no scene in the spec",
                    "drop it from the plan, or add the scene the director planned",
                )
    d_raw = spec.get("direction")
    d: JsonObject = d_raw if isinstance(d_raw, dict) else {}
    if d:  # the narrative lints below need a direction block to judge: without one the spec keeps the findings it always had
        _lint_narrative(spec, d, d_plan, add)
    for phrase in d.get("must_avoid") or []:
        if not isinstance(phrase, str) or not phrase.strip():
            continue
        for sc in spec["scenes"]:
            hits = [t for t in [*_texts(sc), _narration(sc)] if phrase.lower() in t.lower()]
            if hits:
                add(
                    "warn",
                    "must_avoid",
                    sc.get("id"),
                    f"{phrase!r} shows up in '{hits[0][:40]}'",
                    "the direction says avoid it: cut the line, or change the plan on purpose",
                )
    return f


def persist(spec: JsonObject) -> str:
    h = spec_hash(spec)
    d = config.WORK / "specs"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{h}.json").write_text(json.dumps(normalize(spec), indent=1))
    return h


def load(h: str) -> JsonObject:
    p = config.WORK / "specs" / f"{h}.json"
    if not p.exists():
        msg = f"spec {h} not found: run validate_spec first"
        raise FileNotFoundError(msg)
    return cast("JsonObject", json.loads(p.read_text()))


def capture_meta(capture_id: str) -> JsonObject:
    """
    How a capture was taken (tool, aspect, geometry); written by the capture tools next to the
    pixels, so a spec can be audited for format without re-running anything.
    """
    p = config.WORK / "captures" / capture_id / "capture.json"
    try:
        return cast("JsonObject", json.loads(p.read_text()))
    except OSError, ValueError:
        return {}


def _capture_of(sc: JsonObject) -> tuple[str | None, str]:
    """The capture a scene shows and the field that points at it."""
    if sc.get("capture_id"):
        return str(sc["capture_id"]), "capture_id"
    for key in ("video", "poster", "image"):
        p = sc.get(key)
        if isinstance(p, str) and "captures" in Path(p).parts:
            parts = Path(p).parts
            i = len(parts) - 1 - parts[::-1].index("captures")
            if i + 1 < len(parts) - 1:
                return parts[i + 1], key
    return None, ""


def recaptures(spec: JsonObject, aspect: str) -> list[JsonObject]:
    """Captures the new format cannot reuse, with the call that would redo them."""
    want = fmt(aspect)
    calls = {
        "capture_web": {
            "aspect": aspect,
            "viewport": want["viewport"],
            "device_scale_factor": want["device_scale_factor"],
        },
        "capture_terminal_session": {
            "aspect": aspect,
            "cols": want["cols"],
            "rows": want["rows"],
            "font_size": want["font"],
        },
        "capture_gui": {"aspect": aspect, "size": want["gui"]},
        "capture_terminal": {"aspect": aspect, "cols": want["max_cols"]},
    }
    out, seen = [], set()
    for sc in spec.get("scenes") or []:
        cid, key = _capture_of(sc)
        if not cid or cid in seen:
            continue
        seen.add(cid)
        m = capture_meta(cid)
        have = m.get("aspect")
        if have == aspect:
            continue
        tool = m.get("tool") or "unknown"
        out.append(
            {
                "capture_id": cid,
                "scene": sc.get("id"),
                "field": key,
                "tool": tool,
                "have": have,
                "reason": f"captured for {have}, not {aspect}"
                if have
                else "no capture metadata (format unknown), assume wrong",
                "redo_with": calls.get(tool, {"aspect": aspect}),
            }
        )
    return out


def _clip(line: str, cols: int) -> str:
    return line if len(line) <= cols else line[: cols - 1].rstrip() + "…"


def reformat(spec: JsonObject, aspect: str) -> JsonObject:
    """
    Clone a spec into another aspect and apply that format's rules.

    The edits are lossy (bullets dropped, terminal lines trimmed), so every one of them is reported
    instead of applied silently; `recaptures` lists the captures whose geometry no longer matches.
    """
    fmt(aspect)
    s = normalize(spec)
    s["aspect"] = aspect
    cols = cast("int", FORMATS[aspect]["max_cols"])
    max_bullets = PORTRAIT["max_bullets"] if aspect == "9:16" else 0
    changes = []
    for sc in s["scenes"]:
        ty, sid = sc.get("type"), sc.get("id")
        items = sc.get("items")
        if ty == "bullets" and max_bullets and isinstance(items, list) and len(items) > max_bullets:
            sc["items"] = items[:max_bullets]
            changes.append(
                {
                    "scene": sid,
                    "field": "items",
                    "detail": f"{len(items)} bullets -> {max_bullets} (portrait has no room)",
                    "dropped": items[max_bullets:],
                }
            )
        lines = sc.get("lines")
        if ty == "terminal" and isinstance(lines, list) and lines:
            cut = [_clip(str(ln), cols) for ln in lines]
            if cut != [str(ln) for ln in lines]:
                changes.append(
                    {
                        "scene": sid,
                        "field": "lines",
                        "detail": f"trimmed to {cols} cols",
                        "dropped": [str(ln) for ln in lines if len(str(ln)) > cols],
                    }
                )
                sc["lines"] = cut
    return {"spec": s, "changes": changes, "recaptures": recaptures(s, aspect)}
