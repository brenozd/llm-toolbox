from __future__ import annotations

from typing import TYPE_CHECKING, cast

from ...types import JsonObject

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray
    from transcribe_cpp import PCMLike, Session

SAMPLE_RATE = 16000
# Fixed windows: a 640 s buffer crashed the native engine (segfault), 160 s decoded fine.
CHUNK_S = 60


def load_audio(path: str) -> NDArray[np.float32]:
    """Decode any container PyAV reads (ogg/opus, m4a, mp3, wav...) to 16 kHz mono float32."""
    # lazy: av/numpy are only needed when a transcription actually runs
    import av  # noqa: PLC0415
    import numpy as np  # noqa: PLC0415

    resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)
    parts: list[NDArray[np.float32]] = []
    with av.open(path, options={"metadata_errors": "ignore"}) as container:
        for frame in container.decode(audio=0):
            resampled = resampler.resample(frame)
            parts.extend(cast("NDArray[np.float32]", f.to_ndarray()).reshape(-1) for f in resampled)
    return np.concatenate(parts) if parts else np.zeros(0, np.float32)


def transcribe(
    session: Session, audio_path: str, language: str | None = None, output_format: str = "json"
) -> str | JsonObject:
    """Transcribe an audio file in 60 s windows. output_format: json (segments) or text."""
    if output_format not in ("json", "text"):
        msg = "output_format must be json or text"
        raise ValueError(msg)
    # lazy: numpy is only needed when a transcription actually runs
    import numpy as np  # noqa: PLC0415

    pcm = load_audio(audio_path)
    step = CHUNK_S * SAMPLE_RATE
    segments: list[JsonObject] = []
    for off in range(0, len(pcm), step):
        # PCMLike omits numpy arrays in its typing, but the runtime accepts float32 buffers.
        chunk = cast("PCMLike", np.ascontiguousarray(pcm[off : off + step]))
        text = session.run(chunk, language=language, timestamps="none").text.strip()
        if text:
            segments.append({"start": off / SAMPLE_RATE, "end": min(off + step, len(pcm)) / SAMPLE_RATE, "text": text})
    text = " ".join(str(s["text"]) for s in segments)
    if output_format == "text":
        return text
    return {"duration": len(pcm) / SAMPLE_RATE, "text": text, "segments": segments}
