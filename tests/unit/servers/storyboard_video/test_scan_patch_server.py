"""Recon (scan/brand/extract), patch_spec branches and the thin server tool wrappers."""

from __future__ import annotations

import asyncio
import sys
from types import SimpleNamespace

import pytest

from llm_toolbox.servers.storyboard_video import config, patch, scan, server
from llm_toolbox.servers.storyboard_video import cutdown as CD  # noqa: N812
from llm_toolbox.servers.storyboard_video import spec as S  # noqa: N812


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WORK", tmp_path / "work")
    root = tmp_path / "repo"
    root.mkdir()
    monkeypatch.setattr(config, "REPO", root)
    (root / "README.md").write_text("# Demo App\n\nFast web app.\n\n```sh\npytest -q\npython main.py\n```\n")
    (root / "package.json").write_text('{"name": "demo", "dependencies": {"react": "1", "next": "1"}}')
    (root / "main.py").write_text("import click\n")
    web = root / "web" / "src"
    web.mkdir(parents=True)
    (web / "styles.css").write_text("body{font-family: Inter, sans-serif;color:#112233;background:#ffffff}\n")
    (web / "other.css").write_text("a{color:#ff0000;font-family: 'DejaVu Sans', sans-serif}\n")
    (root / ".env.example").write_text("# comment\nAPI_URL=http://localhost\n")
    (root / "sub").mkdir()
    (root / "sub" / "logo.svg").write_text("<svg/>")
    return root


def test_scan_repo_detects_web_stack_entrypoints_logos_and_commands(repo):
    r = scan.scan_repo()
    assert r["status"] == "ok"
    assert "js" in r["stacks"]
    assert "web" in r["kinds"]
    assert "main.py" in r["entrypoints"]
    assert "sub/logo.svg" in r["logos"]
    assert r["env_var_names"] == ["API_URL"]
    assert r["readme"]["title"] == "Demo App"
    assert r["readme"]["commands"][0] == {"cmd": "pytest -q", "evidence": "README.md:6"}
    assert scan.scan_repo(max_files=1)["status"] == "ok"  # the walk cap branch


def test_brand_tokens_found_and_guess(repo, tmp_path, monkeypatch):
    found = scan.brand_tokens()
    assert found["status"] == "ok" and found["provenance"] == "found"
    assert found["theme"]["bg"] and found["theme"]["fg"] and found["theme"]["accent"]
    assert found["fonts"] and found["sources"]
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setattr(config, "REPO", empty)
    guess = scan.brand_tokens()
    assert guess["provenance"] == "guess" and guess["theme"]["accent"]


def test_extract_code_snippet_and_range_error(repo):
    out = scan.extract_code(None, "main.py", "1")
    assert out == {"status": "ok", "code": "import click", "source": "main.py:1"}
    span = scan.extract_code(None, "README.md", "1-3")
    assert span["source"] == "README.md:1-3" and "Demo App" in span["code"]
    assert scan.extract_code(None, "main.py", "1-99")["status"] == "error"


def test_patch_apply_add_move_and_error_branches(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WORK", tmp_path)
    base = S.persist(S.normalize({"scenes": [{"id": "a", "type": "title", "title": "A"}]}))
    added = patch.apply(
        base,
        [
            {"op": "add", "value": {"id": "b", "type": "title", "title": "B"}},
            {"op": "move", "scene": "a", "after": "b"},
        ],
    )
    assert added["status"] == "ok" and added["diff"] == ["+ scene b", "> scene a after b"]
    with pytest.raises(KeyError, match="no scene"):
        patch.apply(base, [{"op": "remove", "scene": "ghost"}])
    with pytest.raises(ValueError, match="field"):
        patch.apply(base, [{"op": "replace", "scene": "a"}])
    with pytest.raises(ValueError, match="value"):
        patch.apply(base, [{"op": "add", "value": {}}])
    with pytest.raises(ValueError, match="use replace"):
        patch.apply(base, [{"op": "nope", "scene": "a"}])


def test_preflight_reports_checks_and_browser_failure(repo, monkeypatch):
    class Chromium:
        def launch(self, **kwargs):
            return SimpleNamespace(close=lambda: None)

    class Playwright:
        chromium = Chromium()

    class Ctx:
        def __enter__(self):
            return Playwright()

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(server.shutil, "which", lambda name: f"/usr/bin/{name}")
    fake = SimpleNamespace(sync_playwright=Ctx)
    monkeypatch.setitem(sys.modules, "playwright.sync_api", fake)
    out = asyncio.run(server.preflight())
    assert out["status"] == "ok" and out["exec_enabled"] is False
    assert {"ffmpeg", "chromium"} <= {c["name"] for c in out["checks"]}

    class Broken:
        def launch(self, **kwargs):
            raise RuntimeError("no browser")

    monkeypatch.setitem(sys.modules, "playwright.sync_api", SimpleNamespace(sync_playwright=lambda: _BoomCtx(Broken())))
    bad = asyncio.run(server.preflight())
    assert bad["status"] == "error" and "chromium_error" in {c["name"] for c in bad["checks"]}


class _BoomCtx:
    def __init__(self, chromium):
        self._p = SimpleNamespace(chromium=chromium)

    def __enter__(self):
        return self._p

    def __exit__(self, *args):
        return False


def test_server_tool_wrappers_delegate_and_validate(repo, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WORK", tmp_path)
    monkeypatch.setattr(server.C, "capture_web", lambda *a, **k: {"ok": "web"})
    monkeypatch.setattr(server.C, "capture_terminal", lambda *a, **k: {"ok": "terminal"})
    monkeypatch.setattr(server.C, "capture_terminal_session", lambda *a, **k: {"ok": "session"})
    monkeypatch.setattr(server.C, "capture_gui", lambda *a, **k: {"ok": "gui"})
    monkeypatch.setattr(server.T, "narrate", lambda *a, **k: {"ok": "narrate"})
    monkeypatch.setattr(server.V, "suggest", lambda *a, **k: {"ok": "voices"})
    monkeypatch.setattr(server.R, "shot_list", lambda *a, **k: {"ok": "shots"})
    monkeypatch.setattr(server.R, "stills", lambda *a, **k: [])
    monkeypatch.setattr(server.R, "audit", lambda *a, **k: {"ok": "audit"})
    monkeypatch.setattr(server.R, "status", lambda *a, **k: {"status": "ok"})
    monkeypatch.setattr(server.P, "apply", lambda *a, **k: {"ok": "patch"})
    runs = []

    def fake_start(h, quality):
        runs.append((h, quality))
        return "job1"

    monkeypatch.setattr(server.R, "start", fake_start)
    assert asyncio.run(server.scan_repo())["status"] == "ok"
    assert asyncio.run(server.brand_tokens())["provenance"] == "found"
    assert asyncio.run(server.extract_code("main.py", "1"))["status"] == "ok"
    assert asyncio.run(server.capture_web("http://localhost", []))["ok"] == "web"
    assert asyncio.run(server.capture_terminal("ls"))["ok"] == "terminal"
    assert asyncio.run(server.capture_terminal_session([{"type": "type", "text": "ls"}]))["ok"] == "session"
    assert asyncio.run(server.capture_gui("true"))["ok"] == "gui"
    assert asyncio.run(server.suggest_voices("pt-BR"))["ok"] == "voices"
    assert asyncio.run(server.narrate("h"))["ok"] == "narrate"
    assert asyncio.run(server.shot_list("h"))["ok"] == "shots"
    assert asyncio.run(server.stills("h"))[0].startswith("{")
    assert asyncio.run(server.audit_layout("h"))["ok"] == "audit"
    assert asyncio.run(server.patch_spec("h", []))["ok"] == "patch"
    assert asyncio.run(server.render("h", "bad"))["status"] == "error"
    assert asyncio.run(server.render("h", "draft")) == {"status": "ok", "job_id": "job1"}
    assert runs == [("h", "draft")] and server.render_status("x")["status"] == "ok"
    assert server.get_spec_schema()["title"] == "storyboard-video spec"
    spec = {"scenes": [{"id": "a", "type": "title", "title": "Hi", "duration_s": 3}]}
    validated = server.validate_spec(spec)
    assert validated["status"] == "ok" and validated["spec_hash"]
    reframed = server.reframe(validated["spec_hash"], "9:16")
    assert reframed["status"] == "ok" and reframed["aspect"] == "9:16"
    assert server.reframe("missing")["status"] == "error"
    h = validated["spec_hash"]
    fake = {"spec": S.load(h), "removed": [], "duration_s": 3.0, "lint": []}
    monkeypatch.setattr(CD, "cutdown", lambda *a, **k: fake)
    assert server.cutdown(h, 3)["status"] == "ok"
    monkeypatch.setattr(CD, "cutdown", lambda *a, **k: (_ for _ in ()).throw(CD.CutdownError("x", "no", 1.0)))
    assert server.cutdown(h, 1)["code"] == "x"
    assert server.cutdown("missing", 1)["status"] == "error"
    logged = server.round_log(1, "Q", notes=[{"timecode": "0:01", "severity": "must", "text": "t"}])
    assert logged["status"] == "ok" and logged["path"].endswith("1.md")
    assert server.round_log(0, "Q")["status"] == "error"
    called = []
    monkeypatch.setattr(server.mcp, "run", lambda: called.append(True))
    server.serve()
    assert called == [True]
