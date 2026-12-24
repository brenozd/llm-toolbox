from __future__ import annotations

import asyncio
import sys
import wave
from types import SimpleNamespace

import pytest

from llm_toolbox.servers.audio_transcribe import server
from llm_toolbox.servers.audio_transcribe import tools as t
from llm_toolbox.servers.audio_transcribe.server import mcp

EXPECTED_TOOLS = {"transcribe"}


class FakeSession:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def run(self, pcm, *, language=None, timestamps="auto"):
        self.calls.append((len(pcm), language, timestamps))
        return SimpleNamespace(text=self.replies.pop(0))


class FakePcm:
    """Minimal numpy-array stand-in: len + slicing (chunking math only)."""

    def __init__(self, length):
        self.length = length

    def __len__(self):
        return self.length

    def __getitem__(self, key):
        start, stop, _ = key.indices(self.length)
        return FakePcm(max(0, stop - start))


def _ctx(state):
    return SimpleNamespace(request_context=SimpleNamespace(lifespan_context=state))


def _fake_numpy(monkeypatch):
    monkeypatch.setitem(sys.modules, "numpy", SimpleNamespace(ascontiguousarray=lambda pcm: pcm))


def test_tools_registered():
    tools = asyncio.run(mcp.list_tools())
    assert {tool.name for tool in tools} == EXPECTED_TOOLS


def test_transcribe_json_and_text(monkeypatch):
    _fake_numpy(monkeypatch)
    pcm = FakePcm(t.SAMPLE_RATE + 1)
    monkeypatch.setattr(t, "load_audio", lambda path: pcm)
    monkeypatch.setattr(t, "CHUNK_S", 1)
    session = FakeSession([" hello ", "world"])
    out = t.transcribe(session, "audio.wav")
    assert out == {
        "duration": 1.0000625,
        "text": "hello world",
        "segments": [
            {"start": 0.0, "end": 1.0, "text": "hello"},
            {"start": 1.0, "end": 1.0000625, "text": "world"},
        ],
    }
    assert session.calls == [(t.SAMPLE_RATE, None, "none"), (1, None, "none")]

    session = FakeSession([" hi ", " "])
    assert t.transcribe(session, "audio.wav", language="pt", output_format="text") == "hi"


def test_transcribe_rejects_unknown_output_format():
    with pytest.raises(ValueError, match="output_format"):
        t.transcribe(FakeSession([]), "audio.wav", output_format="srt")


def test_load_audio_decodes_and_resamples(tmp_path):
    np = pytest.importorskip("numpy")
    pytest.importorskip("av")
    path = tmp_path / "tone.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(48000)
        wav.writeframes(b"\x00\x00" * 2 * 4800)
    pcm = t.load_audio(str(path))
    assert pcm.dtype == np.float32
    assert pcm.ndim == 1
    assert len(pcm) == pytest.approx(t.SAMPLE_RATE * 0.1, abs=800)
    assert np.allclose(pcm, 0.0)


def test_lifespan_yields_empty_model_state():
    async def run():
        async with server.lifespan(mcp) as state:
            return state

    state = asyncio.run(run())
    assert isinstance(state, server.ModelState)
    assert state.model is None
    assert state.session is None


def test_session_loads_model_lazily_and_caches(monkeypatch):
    calls = []
    fake_model = SimpleNamespace(session=lambda: "fake-session")
    fake_transcribe_cpp = SimpleNamespace(Model=lambda path: calls.append(path) or fake_model)
    fake_hf = SimpleNamespace(hf_hub_download=lambda repo, filename: f"{repo}/{filename}")
    monkeypatch.setitem(sys.modules, "transcribe_cpp", fake_transcribe_cpp)
    monkeypatch.setitem(sys.modules, "huggingface_hub", fake_hf)
    monkeypatch.setenv("ASR_MODEL_REPO", "org/repo")
    monkeypatch.setenv("ASR_MODEL_FILE", "m.gguf")

    state = server.ModelState()
    ctx = _ctx(state)
    assert server._session(ctx) == "fake-session"
    assert server._session(ctx) == "fake-session"
    assert calls == ["org/repo/m.gguf"]
    assert state.model is fake_model


def test_server_transcribe_delegates_to_tools(monkeypatch):
    seen = []
    monkeypatch.setattr(server, "_session", lambda ctx: "fake-session")
    monkeypatch.setattr(
        server.t,
        "transcribe",
        lambda session, path, language, output_format: seen.append((session, path, language, output_format)) or "ok",
    )
    assert server.transcribe(_ctx(None), "a.ogg", language="en", output_format="text") == "ok"
    assert seen == [("fake-session", "a.ogg", "en", "text")]
