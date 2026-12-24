from __future__ import annotations

import json
import os
import subprocess

import pytest

from llm_toolbox import lazy


@pytest.fixture
def cache_env(tmp_path, monkeypatch):
    path = tmp_path / "cache"
    monkeypatch.setenv("LAZY_MCP_CACHE_DIR", str(path))
    return path


def _shim(name="demo", argv=None):
    return lazy.Shim(name, argv or ["docker", "run", "-i", "--rm", "img:1.0"])


def test_slot_and_image_tag_and_tail():
    assert lazy._slot("a b/c") == "a_b_c"
    assert lazy._slot("") == "_"
    assert lazy.image_tag(["docker", "run", "img:1.2"]) == "1.2"
    assert lazy.image_tag(["docker", "run", "img"]) == "latest"
    assert lazy.image_tag([]) == "latest"
    assert lazy.tail_of("") == ""
    assert lazy.tail_of("boom") == " (boom)"
    assert lazy._dumps({"a": 1}) == '{"a":1}'


def test_patch_capabilities_merges_existing():
    result = {"capabilities": {"resources": {}}}
    assert lazy.patch_capabilities(result)["capabilities"]["tools"]["listChanged"] is True
    assert result["capabilities"]["resources"] == {}
    fresh = lazy.patch_capabilities({})
    assert fresh["capabilities"]["tools"]["listChanged"] is True


def test_cache_root_and_idle_env(monkeypatch, tmp_path):
    monkeypatch.setenv("LAZY_MCP_CACHE_DIR", str(tmp_path / "explicit"))
    assert lazy.cache_root() == str(tmp_path / "explicit")
    monkeypatch.delenv("LAZY_MCP_CACHE_DIR")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg"))
    assert lazy.cache_root() == str(tmp_path / "xdg" / "llm-toolbox" / "lazy-mcp")
    monkeypatch.delenv("XDG_CACHE_HOME")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert lazy.cache_root() == str(tmp_path / "home" / ".cache" / "llm-toolbox" / "lazy-mcp")

    monkeypatch.delenv("LAZY_MCP_IDLE_SECONDS", raising=False)
    assert lazy.Shim._idle_seconds() == lazy.DEFAULT_IDLE
    monkeypatch.setenv("LAZY_MCP_IDLE_SECONDS", "0")
    assert lazy.Shim._idle_seconds() == 0.0
    monkeypatch.setenv("LAZY_MCP_IDLE_SECONDS", "5")
    assert lazy.Shim._idle_seconds() == 5.0
    monkeypatch.setenv("LAZY_MCP_IDLE_SECONDS", "bad")
    assert lazy.Shim._idle_seconds() == lazy.DEFAULT_IDLE


def test_cache_save_load_and_permissions(cache_env):
    cache = lazy.Cache("demo", ["docker", "run", "img:1.0"])
    data = cache.build({"protocolVersion": "2024-11-05"}, {"tools": [{"name": "echo"}]})
    cache.save(data)
    assert os.path.exists(cache.path)
    assert (os.stat(cache.path).st_mode & 0o777) == 0o600
    assert (os.stat(cache.dir).st_mode & 0o777) == 0o700
    loaded = cache.load()
    assert loaded is not None
    assert loaded["schema"] == lazy.SCHEMA
    assert loaded["name"] == "demo"
    assert loaded["tools"] == [{"name": "echo"}]
    assert loaded["resources"] is None


def test_cache_load_rejects_bad_files(cache_env):
    cache = lazy.Cache("demo", ["docker", "run", "img:1.0"])
    os.makedirs(cache.dir, exist_ok=True)
    with open(cache.path, "w", encoding="utf-8") as fh:
        fh.write("not json")
    assert cache.load() is None
    with open(cache.path, "w", encoding="utf-8") as fh:
        json.dump({"schema": 999, "name": "demo"}, fh)
    assert cache.load() is None
    with open(cache.path, "w", encoding="utf-8") as fh:
        json.dump({"schema": lazy.SCHEMA, "name": "other"}, fh)
    assert cache.load() is None
    with open(cache.path, "w", encoding="utf-8") as fh:
        json.dump([], fh)
    assert cache.load() is None
    assert lazy.Cache("demo", ["docker", "run", "img:1.0"]).load() is None


def test_cache_drop_stale_spares_sibling_and_unreadable(cache_env):
    cache = lazy.Cache("demo", ["docker", "run", "img:1.0"])
    os.makedirs(cache.dir, exist_ok=True)
    sibling = os.path.join(cache.dir, "demo-exec-1.0.json")
    old = os.path.join(cache.dir, "demo-0.9.json")
    broken = os.path.join(cache.dir, "demo-bad.json")
    with open(sibling, "w", encoding="utf-8") as fh:
        json.dump({"name": "demo-exec"}, fh)
    with open(old, "w", encoding="utf-8") as fh:
        json.dump({"name": "demo"}, fh)
    with open(broken, "w", encoding="utf-8") as fh:
        fh.write("{bad")
    data = cache.build({}, {"tools": []})
    cache.save(data)
    assert os.path.exists(sibling)
    assert not os.path.exists(old)
    assert os.path.exists(broken)
    assert cache._belongs_to_us(os.path.join(cache.dir, "missing.json")) is False


def test_from_cache_branches(cache_env):
    shim = _shim()
    assert shim._from_cache("unknown/method") is None
    assert shim._from_cache("tools/list") is None
    shim.cached = {"tools": None}
    assert shim._from_cache("tools/list") is None
    shim.cached = {"tools": [{"name": "echo"}]}
    out = shim._from_cache("tools/list")
    assert out == {"tools": [{"name": "echo"}]}
    out["tools"].append({"name": "x"})
    assert shim.cached["tools"] == [{"name": "echo"}]


def test_shim_write_reply_fail_raw(capsys, cache_env):
    shim = _shim()
    shim.reply(1, {"ok": True})
    shim.fail(2, "nope")
    shim._write_raw("notify")
    raw_lines = capsys.readouterr().out.splitlines()
    lines = [json.loads(line) for line in raw_lines[:2]]
    assert lines[0] == {"jsonrpc": "2.0", "id": 1, "result": {"ok": True}}
    assert lines[1]["error"] == {"code": -32603, "message": "nope"}
    assert raw_lines[2] == "notify"


def test_handle_ping_and_cached_initialize(capsys, cache_env):
    cache = lazy.Cache("demo", ["docker", "run", "img:1.0"])
    cache.save(
        cache.build(
            {"protocolVersion": "2024-11-05", "capabilities": {}, "serverInfo": {"name": "x"}},
            {"tools": [{"name": "echo"}]},
        )
    )
    shim = _shim()
    shim.handle({"jsonrpc": "2.0", "id": 1, "method": "ping"}, '{"id":1}')
    shim.handle(
        {"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}, '{"id":2}'
    )
    shim.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}, '{"id":3}')
    shim.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}, "{}")
    shim.handle({"jsonrpc": "2.0", "id": 4, "result": {}}, '{"id":4}')
    out = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert out[0] == {"jsonrpc": "2.0", "id": 1, "result": {}}
    assert out[1]["result"]["capabilities"]["tools"]["listChanged"] is True
    assert out[2] == {"jsonrpc": "2.0", "id": 3, "result": {"tools": [{"name": "echo"}]}}
    assert len(out) == 3


def test_handle_forwards_uncached_request(cache_env, monkeypatch):
    shim = _shim()
    shim._spawn_then_flush = lambda: None
    shim.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {}}, '{"id":1}')
    assert shim.state == "starting"
    assert shim.queue[0][0]["id"] == 1


def test_from_child_dispatch(capsys, cache_env):
    shim = _shim()
    slot = [None]
    shim.internal["lazy-mcp:3"] = slot
    shim._from_child({"jsonrpc": "2.0", "id": "lazy-mcp:3", "result": {}}, "line")
    assert slot[0] == {"jsonrpc": "2.0", "id": "lazy-mcp:3", "result": {}}
    shim._from_child({"jsonrpc": "2.0", "id": "lazy-mcp:7", "result": {}}, "late")
    shim._from_child({"jsonrpc": "2.0", "id": "lazy-mcp:client-7", "result": {}}, "client")
    shim.cached = {"tools": []}
    shim._from_child({"jsonrpc": "2.0", "method": "notifications/tools/list_changed"}, "notify")
    assert shim.cached is None
    shim.inflight.add(5)
    shim._from_child({"jsonrpc": "2.0", "id": 5, "result": {}}, "resp")
    assert 5 not in shim.inflight
    out = capsys.readouterr().out.splitlines()
    assert out == ["client", "notify", "resp"]


def test_child_gone_fails_inflight_and_internal(capsys, cache_env):
    shim = _shim()
    proc = object()
    other = object()
    shim.proc = proc
    shim._child_gone(other)
    assert shim.proc is proc
    shim.inflight.add(9)
    shim.internal["lazy-mcp:1"] = [None]
    shim._child_gone(proc)
    assert shim.proc is None
    assert shim.state == "idle"
    assert shim.inflight == set()
    assert shim.internal["lazy-mcp:1"][0] == {"error": {"code": -32603, "message": "MCP server exited"}}
    out = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert out[0]["id"] == 9
    assert "exited before answering" in out[0]["error"]["message"]


def test_tail_and_touch_conflict(cache_env, monkeypatch):
    shim = _shim()
    shim.stderr_tail.extend(["", " one ", "two", "three", "four"])
    assert shim._tail() == "two | three | four"
    monkeypatch.setattr(lazy.time, "time", lambda: 123.0)
    shim._touch()
    assert shim.last_activity == 123.0


def test_deliver_and_enqueue(capsys, cache_env):
    shim = _shim()
    shim._write_child = lambda line: False
    shim._deliver({"jsonrpc": "2.0", "id": 11}, '{"id":11}')
    shim._deliver({"jsonrpc": "2.0"}, "no-id")
    out = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert len(out) == 1
    assert out[0]["id"] == 11
    assert "not available" in out[0]["error"]["message"]
    shim2 = _shim()
    shim2._spawn_then_flush = lambda: None
    shim2._enqueue({"jurisdiction": True}, "raw", start=True)
    assert shim2.state == "starting"
    assert len(shim2.queue) == 1
    shim2.state = "running"
    delivered = []
    shim2._deliver = lambda msg, raw: delivered.append(msg)
    shim2._enqueue({"id": 2}, "raw", start=False)
    assert delivered == [{"id": 2}]
    shim2.queue = [({"id": 3}, "raw")]
    shim2.state = "running"
    assert shim2._take_stranded() == []
    shim2.state = "idle"
    assert shim2._take_stranded() == [{"id": 3}]
    assert shim2.queue == []


def test_docker_argv(cache_env, monkeypatch):
    monkeypatch.setattr(lazy.time, "time", lazy.time.time)
    shim = _shim()
    argv = shim._docker_argv()
    assert argv[:2] == ["docker", "run"]
    assert argv[2:4] == ["--name", shim.container]
    assert shim.container is not None
    assert shim.spawns == 1
    named = _shim(argv=["docker", "run", "--name", "fixed", "img:1.0"])
    out = named._docker_argv()
    assert out == ["docker", "run", "--name", "fixed", "img:1.0"]
    assert named.container is None
    other = lazy.Shim("demo2", ["podman", "run", "img:1.0"])
    assert other._docker_argv() == ["podman", "run", "img:1.0"]


def test_start_child_spawn_error(cache_env, monkeypatch):
    shim = _shim()

    def boom(*args, **kwargs):
        msg = "no binary"
        raise OSError(msg)

    monkeypatch.setattr(lazy.subprocess, "Popen", boom)
    with pytest.raises(lazy.SpawnError, match="cannot start"):
        shim._start_child()


def test_request_success_error_timeout_and_not_accepting(cache_env, monkeypatch):
    shim = _shim()

    def fake_write(line):
        msg = json.loads(line)
        iid = msg["id"]
        with shim.cond:
            shim.internal[iid][0] = {"jsonrpc": "2.0", "id": iid, "result": {"ok": True}}
            shim.cond.notify_all()
        return True

    monkeypatch.setattr(shim, "_write_child", fake_write)
    assert shim._request("initialize", None, 1.0) == {"ok": True}

    def fake_error(line):
        msg = json.loads(line)
        iid = msg["id"]
        with shim.cond:
            shim.internal[iid][0] = {"error": {"message": "boom"}}
            shim.cond.notify_all()
        return True

    monkeypatch.setattr(shim, "_write_child", fake_error)
    with pytest.raises(lazy.SpawnError, match="boom"):
        shim._request("initialize", None, 1.0)

    def fake_empty(line):
        msg = json.loads(line)
        iid = msg["id"]
        with shim.cond:
            shim.internal[iid][0] = {"result": None}
            shim.cond.notify_all()
        return True

    monkeypatch.setattr(shim, "_write_child", fake_empty)
    assert shim._request("initialize", None, 1.0) == {}

    monkeypatch.setattr(shim, "_write_child", lambda line: True)
    with pytest.raises(lazy.SpawnError, match="timeout waiting"):
        shim._request("initialize", None, 0.01)

    monkeypatch.setattr(shim, "_write_child", lambda line: False)
    with pytest.raises(lazy.SpawnError, match="not accepting input"):
        shim._request("initialize", None, 1.0)


def test_request_closing_raises(cache_env, monkeypatch):
    shim = _shim()
    shim.closing = True
    monkeypatch.setattr(shim, "_write_child", lambda line: True)
    with pytest.raises(lazy.SpawnError, match="timeout waiting"):
        shim._request("initialize", None, 10.0)


def test_list_paginates(cache_env, monkeypatch):
    shim = _shim()
    pages = [
        {"tools": [{"name": "a"}], "nextCursor": "c1"},
        {"tools": [{"name": "b"}]},
    ]

    def fake_request(method, params, timeout):
        return pages.pop(0)

    monkeypatch.setattr(shim, "_request", fake_request)
    assert shim._list("tools/list", "tools") == [{"name": "a"}, {"name": "b"}]


def test_fetch_lists_and_failures(cache_env, monkeypatch):
    shim = _shim()

    def fake_list(method, key):
        return [{"name": key}]

    monkeypatch.setattr(shim, "_list", fake_list)
    lists = shim._fetch_lists({"capabilities": {"resources": {}, "prompts": {}}})
    assert lists == {
        "tools": [{"name": "tools"}],
        "resources": [{"name": "resources"}],
        "resourceTemplates": [{"name": "resourceTemplates"}],
        "prompts": [{"name": "prompts"}],
    }

    def fail_list(method, key):
        raise lazy.SpawnError("no")

    monkeypatch.setattr(shim, "_list", fail_list)
    failed = shim._fetch_lists({"capabilities": {"resources": {}, "prompts": {}}})
    assert failed == {"tools": None, "resources": None, "resourceTemplates": None, "prompts": None}


def test_handshake_calls_child(cache_env, monkeypatch):
    shim = _shim()
    calls = []
    monkeypatch.setattr(shim, "_start_child", lambda: calls.append("start"))
    monkeypatch.setattr(shim, "_request", lambda method, params, timeout: {"protocolVersion": "1"})
    monkeypatch.setattr(shim, "_write_child", lambda line: calls.append(line) or True)
    monkeypatch.setattr(shim, "_fetch_lists", lambda initialize: {"tools": []})
    initialize, lists = shim._handshake({"protocolVersion": "1"})
    assert initialize == {"protocolVersion": "1"}
    assert lists == {"tools": []}
    assert calls[0] == "start"
    assert "notifications/initialized" in calls[1]


def test_stop_child_variants(cache_env, monkeypatch):
    shim = _shim()
    shim._stop_child("idle")

    class FakeProc:
        def __init__(self):
            self.stdin = self
            self.closed = False
            self.terminated = False
            self.killed = False
            self.waits = 0

        def close(self):
            self.closed = True

        def wait(self, timeout=None):
            self.waits += 1
            return 0

        def terminate(self):
            self.terminated = True

        def kill(self):
            self.killed = True

    proc = FakeProc()
    shim.proc = proc
    shim._stop_child("idle")
    assert proc.closed
    assert shim.proc is None

    class SlowProc(FakeProc):
        def wait(self, timeout=None):
            self.waits += 1
            if self.waits <= 2:
                raise subprocess.TimeoutExpired("x", 1)
            return 0

    slow = SlowProc()
    shim.proc = slow
    shim.container = "c1"
    monkeypatch.setattr(lazy.subprocess, "run", lambda *a, **k: None)
    shim._stop_child("idle")
    assert slow.terminated


def test_initialize_error_and_spawn_flush(capsys, cache_env, monkeypatch):
    shim = _shim()
    shim._handshake = lambda params: (_ for _ in ()).throw(lazy.SpawnError("boom"))
    shim._stop_child = lambda reason="idle": None
    shim._initialize(1, {})
    reply = json.loads(capsys.readouterr().out)
    assert reply["error"]["code"] == -32603

    shim2 = _shim()
    shim2.cached = {"tools": [{"name": "old"}], "resources": None, "resourceTemplates": None, "prompts": None}
    shim2._handshake = lambda params: ({"serverInfo": {"name": "n"}}, {"tools": [{"name": "new"}]})
    shim2._stop_child = lambda reason="idle": None
    shim2.state = "starting"
    shim2.queue = [({"jsonrpc": "2.0", "id": 2}, '{"id":2}')]
    delivered = []
    shim2._deliver = lambda msg, raw: delivered.append(msg["id"])
    shim2._spawn_then_flush()
    assert delivered == [2]
    out = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert out[0]["method"] == "notifications/tools/list_changed"
    assert shim2.state == "idle"


def test_spawn_flush_failure_and_stranded(capsys, cache_env, monkeypatch):
    shim = _shim()
    shim.state = "starting"
    shim.queue = [({"jsonrpc": "2.0", "id": 1}, '{"id":1}')]

    def failing_handshake(params):
        raise lazy.SpawnError("boom")

    shim._handshake = failing_handshake

    def stop_with_late(reason="idle"):
        shim.queue.append(({"jsonrpc": "2.0", "id": 99}, '{"id":99}'))
        shim.state = "idle"

    shim._stop_child = stop_with_late
    shim._spawn_then_flush()
    out = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [msg["id"] for msg in out] == [1, 99]


def test_refresh_success_and_failure(capsys, cache_env, monkeypatch):
    shim = _shim()
    shim._handshake = lambda params: ({"protocolVersion": "1"}, {"tools": [{"name": "a"}]})
    shim._stop_child = lambda reason="idle": None
    assert shim.refresh() == 0
    err = capsys.readouterr().err
    assert "cached 1 tools" in err
    assert os.path.exists(shim.cache.path)

    shim2 = _shim()
    shim2._handshake = lambda params: (_ for _ in ()).throw(lazy.SpawnError("nope"))
    shim2._stop_child = lambda reason="idle": None
    assert shim2.refresh() == 1
    assert "refresh failed" in capsys.readouterr().err


def test_parse_args_and_main(cache_env, monkeypatch):
    args = lazy.parse_args(["--name", "demo", "--refresh", "--", "echo", "hi"])
    assert args.name == "demo"
    assert args.refresh is True
    assert args.argv == ["echo", "hi"]
    with pytest.raises(SystemExit):
        lazy.parse_args(["--name", "demo"])
    with pytest.raises(SystemExit):
        lazy.parse_args(["--", "echo"])

    served = []
    monkeypatch.setattr(lazy.Shim, "serve", lambda self: served.append(self.name))
    assert lazy.main(["--name", "demo2", "--", "echo"]) == 0
    assert served == ["demo2"]

    monkeypatch.setattr(lazy.Shim, "refresh", lambda self: 3)
    assert lazy.main(["--name", "demo2", "--refresh", "--", "echo"]) == 3


def test_serve_loop_and_shutdown(capsys, cache_env, monkeypatch):
    import io

    shim = _shim()
    shim.closing = True
    stopped = []
    monkeypatch.setattr(shim, "shutdown", lambda code=0: stopped.append(code))

    def boom(msg, raw):
        raise RuntimeError("bad message")

    shim.handle = boom
    monkeypatch.setattr(lazy.sys, "stdin", io.StringIO('{"jsonrpc":"2.0","id":1,"method":"ping"}\n\nnot-json\n[1,2]\n'))
    shim.serve()
    assert stopped == [0]

    shim2 = _shim()
    shim2.closing = True
    monkeypatch.setattr(lazy.os, "_exit", lambda code: stopped.append(("exit", code)))
    shim2.shutdown(5)
    assert ("exit", 5) in stopped


def test_idle_loop_stops_idle_child(cache_env, monkeypatch):
    shim = _shim()
    shim.idle = 0.001
    shim.state = "running"
    shim.last_activity = 0.0
    calls = []

    def fake_sleep(_):
        shim.closing = True

    monkeypatch.setattr(lazy.time, "sleep", fake_sleep)
    monkeypatch.setattr(shim, "_stop_child", lambda reason="idle": calls.append(reason))
    shim._idle_loop()
    assert calls == ["idle"]
