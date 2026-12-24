from __future__ import annotations

import os
import subprocess
import sys
import types

import pytest
from PIL import Image

from llm_toolbox.servers.document_ocr import tools as t
from llm_toolbox.servers.document_ocr.config import Config, ConfigError, load_config

_TSV = "level\tpage\tblock\tpar\tline\tword\tl\tt\tw\th\tconf\ttext"
_TSV_ONE_WORD = _TSV + "\n5\t1\t1\t1\t1\t1\t0\t0\t1\t1\t95\tOlá"


def cfg(tmp_path, **kw) -> Config:
    base = {
        "roots": (tmp_path.resolve(),),
        "max_bytes": 1 << 20,
        "max_pages": 3,
        "timeout_s": 30,
        "dpi": 100,
        "workers": 1,
    }
    return Config(**{**base, **kw})


def test_path_outside_roots_and_symlink_escape(tmp_path):
    inside = tmp_path / "in"
    inside.mkdir()
    secret = tmp_path / "secret.txt"
    secret.write_text("x")
    (inside / "link").symlink_to(secret)
    c = cfg(tmp_path, roots=(inside.resolve(),))
    for bad in (str(secret), str(inside / "link"), str(inside / ".." / "secret.txt")):
        with pytest.raises(t.OcrError, match="outside"):
            t.resolve_path(c, bad)


def test_size_limit(tmp_path):
    f = tmp_path / "big.bin"
    f.write_bytes(b"0" * 100)
    with pytest.raises(t.OcrError, match="larger"):
        t.resolve_path(cfg(tmp_path, max_bytes=10), str(f))


def test_parse_pages():
    assert t.parse_pages(None, 10, 3) == [1, 2, 3]
    assert t.parse_pages("1,3-4", 5, 5) == [1, 3, 4]
    for bad in ("0", "9", "a", "1-9", "1-4"):
        with pytest.raises(t.OcrError, match="pages"):
            t.parse_pages(bad, 5, 3)


def test_layer_ok():
    assert t.layer_ok("Nota fiscal número 12345 emitida em 10/10/2026 para Condomínio Milano")
    assert not t.layer_ok("3")
    assert not t.layer_ok("~~~ ### ||| --- ~~~ ### ||| --- ~~~ ### ||| --- ~~~ ###")


def test_parse_tsv_lines_and_confidence():
    def row(b, ln, w, conf, txt):
        return f"5\t1\t{b}\t1\t{ln}\t{w}\t0\t0\t1\t1\t{conf}\t{txt}"

    tsv = "\n".join(
        [
            _TSV,
            row(1, 1, 1, 90, "Olá"),
            row(1, 1, 2, 80, "mundo"),
            row(1, 2, 1, 20, "xq"),
            row(1, 2, 2, -1, ""),
            "4\t1\t1\t1\t1\t0\t0\t0\t1\t1\t-1\t",
        ]
    )
    text, conf, low = t.parse_tsv(tsv)
    assert text == "Olá mundo\nxq" and low == ["xq"] and conf == pytest.approx(63.33, abs=0.01)


def test_rejects_bad_lang_mode_and_file(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("hello")
    with pytest.raises(t.OcrError, match="lang"):
        t.ocr_document(cfg(tmp_path), str(f), lang="por --psm 0")
    with pytest.raises(t.OcrError, match="mode"):
        t.ocr_document(cfg(tmp_path), str(f), mode="x")
    with pytest.raises(t.OcrError, match="unsupported"):
        t.ocr_document(cfg(tmp_path), str(f))


def test_image_routes_to_ocr_and_warns_low_res(tmp_path, monkeypatch):
    monkeypatch.setattr(t, "run_tesseract", lambda img, lang, timeout: _TSV)
    Image.new("RGB", (300, 200), "white").save(tmp_path / "a.png")
    out = t.ocr_document(cfg(tmp_path), str(tmp_path / "a.png"))
    pg = out["pages"][0]
    assert out["content_is_untrusted"] and pg["source"] == "ocr"
    assert any("low resolution" in w for w in pg["warnings"]) and any("no text" in w for w in pg["warnings"])


def test_missing_file_and_text_layer_on_image(tmp_path, monkeypatch):
    with pytest.raises(t.OcrError, match="not a file"):
        t.resolve_path(cfg(tmp_path), str(tmp_path / "missing.bin"))
    monkeypatch.setattr(t, "run_tesseract", lambda img, lang, timeout: _TSV)
    Image.new("RGB", (300, 200), "white").save(tmp_path / "a.png")
    with pytest.raises(t.OcrError, match="no text layer"):
        t.ocr_document(cfg(tmp_path), str(tmp_path / "a.png"), mode="text_layer")


def test_low_confidence_warning(tmp_path, monkeypatch):
    Image.new("RGB", (300, 200), "white").save(tmp_path / "a.png")
    low_tsv = _TSV + "\n5\t1\t1\t1\t1\t1\t0\t0\t1\t1\t20\txq"
    monkeypatch.setattr(t, "run_tesseract", lambda img, lang, timeout: low_tsv)
    pg = t.ocr_document(cfg(tmp_path), str(tmp_path / "a.png"))["pages"][0]
    assert any("low confidence" in w for w in pg["warnings"])
    assert pg["text"] == "xq"


def test_run_tesseract_reports_failure_and_success(monkeypatch):
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(args[0], 1, stdout=b"", stderr=b"boom")

    monkeypatch.setattr(t.subprocess, "run", fake_run)
    with pytest.raises(t.OcrError, match="tesseract failed: boom"):
        t.run_tesseract(Image.new("RGB", (100, 100), "white"), "eng", 5)

    def fake_ok(*args, **kwargs):
        return subprocess.CompletedProcess(args[0], 0, stdout=_TSV_ONE_WORD.encode(), stderr=b"")

    monkeypatch.setattr(t.subprocess, "run", fake_ok)
    assert "Olá" in t.run_tesseract(Image.new("RGB", (100, 100), "white"), "eng", 5)


def test_default_backend_is_tesseract(monkeypatch):
    monkeypatch.delenv("DOCUMENT_OCR_BACKEND", raising=False)
    assert Config().backend == "tesseract"
    assert load_config().backend == "tesseract"


def test_load_config_backend_and_workers(monkeypatch):
    for key in (
        "DOCUMENT_OCR_ROOTS",
        "DOCUMENT_OCR_MAX_MB",
        "DOCUMENT_OCR_MAX_PAGES",
        "DOCUMENT_OCR_TIMEOUT_S",
        "DOCUMENT_OCR_DPI",
        "DOCUMENT_OCR_WORKERS",
        "DOCUMENT_OCR_BACKEND",
    ):
        monkeypatch.delenv(key, raising=False)
    assert load_config().backend == "tesseract"
    assert load_config().workers == (os.cpu_count() or 1)
    monkeypatch.setenv("DOCUMENT_OCR_BACKEND", "rapidocr")
    rapid = load_config()
    assert rapid.backend == "rapidocr"
    assert rapid.workers == 1
    monkeypatch.setenv("DOCUMENT_OCR_WORKERS", "3")
    assert load_config().workers == 3
    monkeypatch.setenv("DOCUMENT_OCR_BACKEND", "nope")
    with pytest.raises(ConfigError, match="DOCUMENT_OCR_BACKEND"):
        load_config()


def test_tesseract_backend_dispatches_to_tesseract_only(tmp_path, monkeypatch):
    def fail_rapid(*_args, **_kwargs):
        raise AssertionError("rapidocr must not be called for the tesseract backend")

    monkeypatch.setattr(t, "_rapidocr_engine", fail_rapid)
    monkeypatch.setattr(t, "run_tesseract", lambda img, lang, timeout: _TSV_ONE_WORD)
    Image.new("RGB", (1200, 1200), "white").save(tmp_path / "a.png")
    out = t.ocr_document(cfg(tmp_path, backend="tesseract"), str(tmp_path / "a.png"))
    pg = out["pages"][0]
    assert pg["source"] == "ocr"
    assert pg["text"] == "Olá"
    assert pg["mean_conf"] == 95.0


def test_rapidocr_backend_dispatches_lazily_and_maps_scores(tmp_path, monkeypatch):
    constructed = []

    class FakeOutput:
        txts = ["Olá mundo", "xq"]
        scores = [0.9, 0.2]

    class FakeEngine:
        def __call__(self, img):
            return FakeOutput()

    def fake_rapidocr():
        engine = FakeEngine()
        constructed.append(engine)
        return engine

    module = types.ModuleType("rapidocr")
    module.RapidOCR = fake_rapidocr
    monkeypatch.setitem(sys.modules, "rapidocr", module)

    def fail_tesseract(*_args, **_kwargs):
        raise AssertionError("tesseract must not be called for the rapidocr backend")

    monkeypatch.setattr(t, "run_tesseract", fail_tesseract)
    Image.new("RGB", (300, 200), "white").save(tmp_path / "a.png")
    t._rapidocr_engine.cache_clear()
    try:
        c = cfg(tmp_path, backend="rapidocr")
        out = t.ocr_document(c, str(tmp_path / "a.png"))
        t.ocr_document(c, str(tmp_path / "a.png"))
    finally:
        t._rapidocr_engine.cache_clear()
    pg = out["pages"][0]
    assert pg["source"] == "ocr"
    assert pg["text"] == "Olá mundo\nxq"
    assert pg["mean_conf"] == pytest.approx(55.0)
    assert pg["low_conf_lines"] == ["xq"]
    assert len(constructed) == 1


def test_rapidocr_backend_missing_extra_reports_error(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "rapidocr", None)
    Image.new("RGB", (300, 200), "white").save(tmp_path / "a.png")
    t._rapidocr_engine.cache_clear()
    try:
        with pytest.raises(t.OcrError, match="rapidocr extra"):
            t.ocr_document(cfg(tmp_path, backend="rapidocr"), str(tmp_path / "a.png"))
    finally:
        t._rapidocr_engine.cache_clear()
