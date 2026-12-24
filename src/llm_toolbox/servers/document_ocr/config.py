from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Backend = Literal["tesseract", "rapidocr"]

_DEFAULT_ROOTS: tuple[Path, ...] = (Path("/data"),)
_DEFAULT_BACKEND: Backend = "tesseract"


class ConfigError(ValueError):
    """Invalid server configuration; message is meant for the user."""


@dataclass(frozen=True)
class Config:
    roots: tuple[Path, ...] = _DEFAULT_ROOTS
    max_bytes: int = 50 * 1024 * 1024
    max_pages: int = 20
    timeout_s: int = 60
    dpi: int = 200
    workers: int = 1
    backend: Backend = _DEFAULT_BACKEND


def _parse_backend(raw: str) -> Backend:
    if raw == "tesseract":
        return "tesseract"
    if raw == "rapidocr":
        return "rapidocr"
    msg = f"DOCUMENT_OCR_BACKEND must be tesseract or rapidocr (got {raw!r})"
    raise ConfigError(msg)


def load_config() -> Config:
    roots = os.environ.get("DOCUMENT_OCR_ROOTS", "/data")
    backend = _parse_backend(os.environ.get("DOCUMENT_OCR_BACKEND", "tesseract"))
    # rapidocr uses 0.4-0.75 GB per worker, so default it to one page at a time.
    default_workers = 1 if backend == "rapidocr" else (os.cpu_count() or 1)
    return Config(
        roots=tuple(Path(r).resolve() for r in roots.split(":") if r),
        max_bytes=int(os.environ.get("DOCUMENT_OCR_MAX_MB", "50")) * 1024 * 1024,
        max_pages=int(os.environ.get("DOCUMENT_OCR_MAX_PAGES", "20")),
        timeout_s=int(os.environ.get("DOCUMENT_OCR_TIMEOUT_S", "60")),
        # 200 dpi puts A4 body text near the ~30 px cap-height Tesseract likes; measured value pending.
        dpi=int(os.environ.get("DOCUMENT_OCR_DPI", "200")),
        workers=int(os.environ.get("DOCUMENT_OCR_WORKERS", str(default_workers))),
        backend=backend,
    )
