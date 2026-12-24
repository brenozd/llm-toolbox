from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from mcp.server.fastmcp import Context, FastMCP
from mcp.server.session import ServerSession

from ...types import JsonObject
from . import tools as t
from .config import load_config

if TYPE_CHECKING:
    from transcribe_cpp import Model, Session


@dataclass
class ModelState:
    model: Model | None = None
    session: Session | None = None


@asynccontextmanager
async def lifespan(_server: FastMCP) -> AsyncIterator[ModelState]:
    # Lazy-load model on first use, not on server startup
    yield ModelState()


McpContext = Context[ServerSession, ModelState, object]

mcp = FastMCP("audio-transcribe", lifespan=lifespan)


def _session(ctx: McpContext) -> Session:
    state = ctx.request_context.lifespan_context
    if state.session is None:
        # lazy: transcribe_cpp loads the native engine and huggingface_hub is only needed on first use
        import transcribe_cpp  # noqa: PLC0415
        from huggingface_hub import hf_hub_download  # noqa: PLC0415

        config = load_config()
        model = transcribe_cpp.Model(hf_hub_download(config.repo, config.filename))
        state.model = model
        state.session = model.session()
    return state.session


@mcp.tool()
def transcribe(
    ctx: McpContext, audio_path: str, language: str | None = None, output_format: str = "json"
) -> str | JsonObject:
    """Transcribe a local audio file (ogg/opus, m4a, mp3, wav...) to text with Parakeet. language: optional code such as 'pt' or 'en' (auto-detected when omitted). output_format: 'json' (60 s segments with timestamps, default) or 'text'."""
    return t.transcribe(_session(ctx), audio_path, language, output_format)


def serve() -> None:
    mcp.run()


if __name__ == "__main__":
    serve()
