"""Voice-note encoding: Ogg/Opus 24 kHz, 32 kbps voip, in-process with PyAV (no ffmpeg binary)."""

from __future__ import annotations

from pathlib import Path

import av

SAMPLE_RATE = 24000
BIT_RATE = 32000
LAYOUT = "mono"


def convert_to_opus_ogg(src: Path, dst: Path) -> None:
    """Encode src to an Ogg/Opus voice note at dst. dst must live outside the media dir."""
    try:
        _encode(src, dst)
    except (av.FFmpegError, IndexError, OSError, ValueError) as exc:
        dst.unlink(missing_ok=True)
        msg = "audio conversion failed"
        raise RuntimeError(msg) from exc


def _encode(src: Path, dst: Path) -> None:
    with av.open(str(src)) as inp, av.open(str(dst), "w", format="ogg") as out:
        if not inp.streams.audio:
            msg = "no audio stream"
            raise ValueError(msg)
        stream = out.add_stream("libopus", rate=SAMPLE_RATE)
        stream.codec_context.bit_rate = BIT_RATE
        stream.codec_context.layout = LAYOUT
        stream.codec_context.options = {"application": "voip"}
        resampler = av.AudioResampler(format="s16", layout=LAYOUT, rate=SAMPLE_RATE)
        for frame in inp.decode(audio=0):
            for resampled in resampler.resample(frame):
                for packet in stream.encode(resampled):
                    out.mux(packet)
        for resampled in resampler.resample(None):
            for packet in stream.encode(resampled):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
