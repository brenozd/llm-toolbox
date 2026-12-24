# audio-transcribe

MCP server exposing speech-to-text transcription via NVIDIA Parakeet-TDT 0.6B v3 running on
[transcribe-cpp](https://github.com/handy-computer/transcribe.cpp) (ggml, CPU), over stdio.
Formerly `faster-whisper-mcp` (renamed in 0.3.0).

> **Non-obvious:** the model loads lazily on the first `transcribe` call, not
> at server startup — the first transcription in a session is slower while
> the model downloads/initializes. Starting the server and listing tools never
> loads the heavy native/ML dependencies.

> **Non-obvious:** the model (`parakeet-tdt-0.6b-v3-Q8_0.gguf`, ~740 MB) is downloaded from
> Hugging Face into the cache on first use; no weights are shipped.

> **Non-obvious:** why Parakeet and not Whisper. On 80 public pt-BR clips (FLEURS + Common Voice,
> read speech, ~12 min) plus 20 with 10 s of silence inserted, 12 CPU threads: Parakeet WER 0.055 / 0.057
> in 46 s; faster-whisper `large-v3-turbo` 0.049 / 0.041 in 644 s; `small` 0.093 / 0.114 in 260 s.
> Silero VAD made `small` worse (0.121). Not measured on noisy real-world audio.

> **Non-obvious:** audio is cut into fixed 60 s windows (a 640 s buffer segfaulted the native
> engine), so a word on a boundary can be split; there is no `initial_prompt`/hotwords, Parakeet has none.

## Config

No config file. Behavior is tuned with env vars, all optional; `audio-transcribe.example.json`
lists them with their defaults for reference:

| Var | Default | Notes |
|---|---|---|
| `ASR_MODEL_REPO` | `handy-computer/parakeet-tdt-0.6b-v3-gguf` | Hugging Face repo with the GGUF |
| `ASR_MODEL_FILE` | `parakeet-tdt-0.6b-v3-Q8_0.gguf` | File in that repo (`Q4_K_M` is 485 MB, unmeasured) |

`audio_path` must be a path the server process can read (in a container, mount the host path).

## Dependency pins

`transcribe-cpp==0.2.3` is pinned exactly: it is a 0.x API and the native library ships separately.
The package extra is `audio` (`huggingface_hub>=0.24,<2`, `numpy>=1.26,<3`, `av>=19,<20`).

## Run

The server speaks MCP over stdio:

```bash
llm-toolbox mcp start audio-transcribe
```

Or via the package CLI in a client config:

```json
{
  "mcpServers": {
    "audio-transcribe": {
      "command": "llm-toolbox",
      "args": ["mcp", "start", "audio-transcribe"]
    }
  }
}
```

## Tools

| Tool | Description |
|---|---|
| `transcribe` | Transcribe a local audio file (ogg/opus, m4a, mp3, wav…) to text. `language` is optional (e.g. `pt`); `output_format` is `json` (60 s segments with timestamps, default) or `text` |

## Tests

```bash
uv run pytest -q tests/unit/servers/audio_transcribe tests/integration/test_audio.py
```
