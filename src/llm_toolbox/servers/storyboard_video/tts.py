"""
Offline narration: Pocket TTS (Kyutai, CPU-only Rust binary) -> one WAV per narrated scene.

The binary and the voice/model weights are baked into the image (no runtime download). The voice sets
pace and expressiveness (there is no speed knob): see voices.py. Synthesis is cached on
text+voice+lang, so re-running narrate only pays for the lines that actually changed.
"""

from __future__ import annotations

import array
import hashlib
import json
import random
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import cast

from ...types import JsonObject, JsonValue
from . import config, cues, voices
from . import spec as S  # noqa: N812

LANGS = voices.LANG_TAG
TTS_TIMEOUT_S = 180  # one [beat] part; a cold model load is ~2 s, a long part a few seconds more


class Engine:
    """`pocket-tts generate` as a subprocess. Tests monkeypatch `_engine` with a fake of the same `create`."""

    def create(self, text: str, voice: str, lang: str) -> tuple[list[float], int]:
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "o.wav"
            r = subprocess.run(  # noqa: PLW1510, S603
                [
                    str(config.MODEL),
                    "generate",
                    "-q",
                    "--language",
                    lang,
                    "--voice",
                    voice,
                    "--text",
                    text,
                    "--output-path",
                    str(out),
                ],
                capture_output=True,
                text=True,
                stdin=subprocess.DEVNULL,
                timeout=TTS_TIMEOUT_S,
                env=config.tts_env(),
            )
            if r.returncode or not out.is_file():
                msg = f"pocket-tts failed (rc={r.returncode}): {(r.stderr or r.stdout).strip()[-400:]}"
                raise RuntimeError(msg)
            with wave.open(str(out), "rb") as w:
                if (w.getnchannels(), w.getsampwidth()) != (1, 2):
                    msg = f"pocket-tts wrote {w.getnchannels()} ch / {8 * w.getsampwidth()} bit, expected mono 16 bit"
                    raise RuntimeError(msg)
                pcm = array.array("h", w.readframes(w.getnframes()))
                return [x / 32768 for x in pcm], w.getframerate()


_ENGINE: Engine | None = None


def _engine() -> Engine:
    global _ENGINE  # noqa: PLW0603
    if _ENGINE is None:
        if not Path(config.MODEL).is_file():
            msg = f"TTS binary missing: {config.MODEL} (baked into the image at build time)"
            raise FileNotFoundError(msg)
        _ENGINE = Engine()
    return _ENGINE


def pronounce(text: str, say: JsonObject | None) -> str:
    """
    Apply spec.say to the text *before* synthesis: TTS mangles identifiers, so the author
    spells the spoken form ('LD_PRELOAD' -> 'el di preload'). Longest key first, whole tokens
    only, so a mapping for 'go' never rewrites 'gopher'.
    """
    mapping = say or {}
    for k in sorted(mapping, key=len, reverse=True):
        if not k:
            continue
        spoken = str(mapping[k])

        def repl(_m: re.Match[str], v: str = spoken) -> str:
            return v

        text = re.sub(rf"(?<![\w-]){re.escape(k)}(?![\w-])", repl, text)
    return text


def cache_key(text: str, voice: str, lang: str) -> str:
    """
    text+voice+lang *and* the binary identity: re-baking the engine must invalidate the
    WAVs the previous one synthesized (same text, different voice).
    """
    return hashlib.sha256(f"{text}\x00{voice}\x00{lang}\x00{config.model_id()}".encode()).hexdigest()[:16]


def _pcm(samples: JsonValue) -> bytes:
    if hasattr(samples, "astype"):  # numpy fast path
        return cast("bytes", (samples.clip(-1.0, 1.0) * 32767).astype("<i2").tobytes())
    return array.array("h", (max(-32768, min(32767, int(s * 32767))) for s in samples)).tobytes()


def _write_wav(path: Path, samples: JsonValue, sr: int) -> None:
    _write_pcm(path, _pcm(samples), sr)


def _write_pcm(path: Path, pcm: bytes, sr: int) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes(pcm)


BEAT_S = 0.45  # a [beat] in the narration: a breath between two ideas
ROOM_PEAK = 20  # int16 peak of the room tone (~ -64 dBFS): never digital silence, far under the -38 dB pause detector


def room_tone(seconds: float, sr: int) -> bytes:
    """Deterministic low-level noise for a pause, so a pause does not sound like the audio dropping out."""
    rng = random.Random(7)  # noqa: S311
    return array.array("h", (rng.randint(-ROOM_PEAK, ROOM_PEAK) for _ in range(int(seconds * sr)))).tobytes()


def synthesize(eng: Engine, text: str, voice: str, lang: str) -> tuple[bytes, int]:
    """
    One scene line -> PCM. `[beat]` splits the line: each part is synthesized on its own and the parts
    are joined by BEAT_S of room tone (the TTS never sees the marker, so it cannot read it out).
    """
    parts = [x for x in S.BEAT.split(text) if x.strip()]
    pcm, sr = [], 24000
    for i, part in enumerate(parts):
        samples, sr = eng.create(part, voice=voice, lang=LANGS[lang])
        if i:
            pcm.append(room_tone(BEAT_S, sr))
        pcm.append(_pcm(samples))
    return b"".join(pcm), sr


def wav_seconds(path: Path) -> float:
    """Real duration from the file itself: the timeline must use what was spoken, not an estimate."""
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate() or 1)


def _voice_of(spec: JsonObject, sc: JsonObject) -> str:
    v = sc.get("voice") or spec.get("voice") or voices.DEFAULT[spec["lang"]]
    if v not in voices.names(
        spec["lang"]
    ):  # narrate never lints: an old spec (pf_dora) or a pt-only voice in en fails here
        msg = f"voice {v!r} is not a catalogue voice for {spec['lang']}: use one of {voices.names(spec['lang'])}"
        raise ValueError(msg)
    return v


def words_of(narration: str, wav: Path, say: JsonObject | None) -> list[JsonObject]:
    """
    Estimated word timings of the *written* narration (the one a cue names), weighted by how each
    word is spoken after spec.say.
    """
    clean = S.BEAT.sub(
        " ", re.sub(r"(\w)(\s*\[beat\])", r"\1,\2", narration, flags=re.IGNORECASE)
    ).strip()  # a beat is a phrase boundary
    return cues.align(clean, wav, lambda w: pronounce(w, say))


def narrate(h: str, scratch: bool = False) -> JsonObject:  # noqa: FBT002
    """
    Synthesize every narrated scene of spec `h` into /work/audio/<h>/, one WAV per scene, and
    write manifest.json with the measured durations that spec.timeline() then uses.

    `scratch=True` is the animatic pass: same engine, same cache key, same WAVs -- the manifest is
    only *labelled* (`"scratch": true`) so a reader can tell the pass it came from. The
    label is metadata, not part of the cache key or of `resolved_hash`: narrating scratch first and
    final second reuses the same lines (that is the point) and the final id does not move.
    """
    spec = S.load(h)
    scenes = [sc for sc in spec["scenes"] if S._narration(sc)]  # noqa: SLF001
    lang = spec.get("lang")
    if lang not in LANGS:
        msg = f"spec.lang must be one of {sorted(LANGS)} to narrate (got {lang!r})"
        raise ValueError(msg)
    d = config.WORK / "audio" / h
    d.mkdir(parents=True, exist_ok=True)
    man = {"spec_hash": h, "lang": lang, "scratch": bool(scratch), "scenes": {}}
    eng, made = None, 0
    for sc in scenes:
        voice = _voice_of(spec, sc)
        text = pronounce(sc["narration"], spec.get("say"))
        key = cache_key(text + (f"\x00beat{BEAT_S}" if S.BEAT.search(text) else ""), voice, lang)
        p = d / f"{sc['id']}-{key}.wav"  # scene id in the name: identical lines keep separate files
        if not p.exists():  # same line, voice and engine narrated under another spec hash: copy, don't re-synthesize
            old = next(iter(sorted(config.WORK.glob(f"audio/*/*-{key}.wav"))), None)
            if old:
                shutil.copy(old, p)
        if not p.exists():
            eng = eng or _engine()
            _write_pcm(p, *synthesize(eng, text, voice, lang))
            made += 1
        man["scenes"][sc["id"]] = {
            "key": key,
            "path": str(p),
            "duration_s": round(wav_seconds(p), 3),
            "voice": voice,
            "lang": lang,
            "text": text,
            "words": words_of(sc["narration"], p, spec.get("say")),
            "align": "estimated",
        }
    man["synthesized"], man["cached"] = made, len(scenes) - made
    man["total_s"] = round(sum(x["duration_s"] for x in man["scenes"].values()), 3)
    (d / "manifest.json").write_text(json.dumps(man, indent=1))
    return {
        "status": "ok",
        "audio_dir": str(d),
        "lang": lang,
        "synthesized": made,
        "cached": man["cached"],
        "total_s": man["total_s"],
        "scratch": bool(scratch),
        "scenes": [{"id": sid, **v} for sid, v in man["scenes"].items()],
        "note": "" if scenes else "spec has no narration; nothing to synthesize",
    }
