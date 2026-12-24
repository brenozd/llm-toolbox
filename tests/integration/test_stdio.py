from __future__ import annotations

import pytest

pytestmark = pytest.mark.integration

WOODPECKER_TOOLS = {
    "woodpecker_orgs",
    "woodpecker_org_permissions",
    "woodpecker_org_secrets",
    "woodpecker_org_registries",
    "woodpecker_repos",
    "woodpecker_repo_branches",
    "woodpecker_repo_permissions",
    "woodpecker_repo_pull_requests",
    "woodpecker_repo_secrets",
    "woodpecker_repo_registries",
    "woodpecker_repo_cron",
    "woodpecker_pipelines",
    "woodpecker_pipeline_config",
    "woodpecker_pipeline_metadata",
    "woodpecker_pipeline_logs",
    "woodpecker_queue_pipelines",
    "woodpecker_queue_info",
    "woodpecker_secrets",
    "woodpecker_registries",
    "woodpecker_agents",
    "woodpecker_agent_tasks",
    "woodpecker_forges",
    "woodpecker_users",
    "woodpecker_user_self",
    "woodpecker_user_feed",
    "woodpecker_user_repos",
    "woodpecker_server_info",
    "woodpecker_create_org_secret",
    "woodpecker_trigger_pipeline",
}
VIKUNJA_TOOLS = {
    "vikunja_projects",
    "vikunja_tasks",
    "vikunja_task",
    "vikunja_comments",
    "vikunja_labels",
    "vikunja_create_task",
    "vikunja_update_task",
    "vikunja_add_comment",
    "vikunja_add_label",
}


def _by_id(responses):
    return {msg["id"]: msg for msg in responses if "id" in msg}


def test_woodpecker_stdio_initialize_and_tools_list(stdio_session, temp_config):
    cfg = temp_config({"base_url": "https://woodpecker.example", "token": "tok"})
    responses, proc = stdio_session("woodpecker", {"WOODPECKER_MCP_CONFIG": str(cfg)})
    assert proc.returncode == 0, proc.stderr
    msgs = _by_id(responses)
    assert msgs[1]["result"]["serverInfo"]["name"] == "woodpecker"
    assert {t["name"] for t in msgs[2]["result"]["tools"]} == WOODPECKER_TOOLS


def test_vikunja_stdio_initialize_and_tools_list(stdio_session, temp_config):
    cfg = temp_config({"base_url": "https://vikunja.example", "token": "tok"})
    responses, proc = stdio_session("vikunja", {"VIKUNJA_MCP_CONFIG": str(cfg)})
    assert proc.returncode == 0, proc.stderr
    msgs = _by_id(responses)
    assert msgs[1]["result"]["serverInfo"]["name"] == "vikunja"
    assert {t["name"] for t in msgs[2]["result"]["tools"]} == VIKUNJA_TOOLS


def test_woodpecker_start_fails_cleanly_without_config(run_cli):
    res = run_cli("mcp", "start", "woodpecker", env={"WOODPECKER_MCP_CONFIG": "/nonexistent/config.json"}, timeout=30)
    assert res.returncode == 1
    assert "cannot start woodpecker" in res.stderr


def _clean_env(env):
    import os

    full = {k: v for k, v in os.environ.items() if not k.endswith("_MCP_CONFIG")}
    full.update(env or {})
    return full


def _stdio_rpc(name, env, calls, timeout=30.0):
    import json
    import queue
    import subprocess
    import sys
    import threading
    import time

    proc = subprocess.Popen(
        [sys.executable, "-m", "llm_toolbox", "mcp", "start", name],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
        env=_clean_env(env),
    )
    lines = queue.Queue()
    errors = []
    threading.Thread(target=lambda: [lines.put(line) for line in proc.stdout], daemon=True).start()
    threading.Thread(target=lambda: [errors.append(line) for line in proc.stderr], daemon=True).start()
    deadline = time.monotonic() + timeout
    responses = {}

    def send(msg):
        proc.stdin.write(json.dumps(msg) + "\n")
        proc.stdin.flush()

    def wait_for(rid):
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise AssertionError(f"timeout waiting for id={rid}; stderr={''.join(errors)}")
            try:
                line = lines.get(timeout=min(left, 0.2))
            except queue.Empty:
                if proc.poll() is not None:
                    raise AssertionError(f"server exited before id={rid}; stderr={''.join(errors)}") from None
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if isinstance(msg, dict) and msg.get("id") == rid:
                responses[rid] = msg
                return

    try:
        send(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest", "version": "1"},
                },
            }
        )
        wait_for(1)
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        for rid, method, params in calls:
            msg = {"jsonrpc": "2.0", "id": rid, "method": method}
            if params is not None:
                msg["params"] = params
            send(msg)
            wait_for(rid)
    finally:
        try:
            proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=10)
        except OSError, subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)
    return responses, "".join(errors), proc.returncode


class _FakeUpstream:
    def __init__(self, routes):
        import json
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        paths = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                paths.append(self.path)
                status, payload = routes.get(self.path, (404, {"error": "not found"}))
                body = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.paths = paths

    @property
    def url(self):
        host, port = self.server.server_address
        return f"http://{host}:{port}"

    def __enter__(self):
        import threading

        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


def test_woodpecker_tools_call_against_fake_upstream(temp_config):
    with _FakeUpstream({"/api/orgs": (200, [{"id": 1, "full_name": "acme"}])}) as upstream:
        cfg = temp_config({"base_url": upstream.url, "token": "tok"})
        responses, stderr, code = _stdio_rpc(
            "woodpecker",
            {"WOODPECKER_MCP_CONFIG": str(cfg)},
            [
                (2, "tools/list", None),
                (3, "tools/call", {"name": "woodpecker_orgs", "arguments": {}}),
            ],
        )
        assert code == 0, stderr
        assert {t["name"] for t in responses[2]["result"]["tools"]} == WOODPECKER_TOOLS
        assert "result" in responses[3], responses[3]
        text = responses[3]["result"]["content"][0]["text"]
        assert "acme" in text
        assert upstream.paths == ["/api/orgs"]


def test_vikunja_tools_call_against_fake_upstream(temp_config):
    with _FakeUpstream({"/api/v1/projects": (200, [{"id": 7, "title": "Inbox"}])}) as upstream:
        cfg = temp_config({"base_url": upstream.url, "token": "tok"})
        responses, stderr, code = _stdio_rpc(
            "vikunja",
            {"VIKUNJA_MCP_CONFIG": str(cfg)},
            [
                (2, "tools/list", None),
                (3, "tools/call", {"name": "vikunja_projects", "arguments": {}}),
            ],
        )
        assert code == 0, stderr
        assert {t["name"] for t in responses[2]["result"]["tools"]} == VIKUNJA_TOOLS
        assert "result" in responses[3], responses[3]
        text = responses[3]["result"]["content"][0]["text"]
        assert "Inbox" in text
        assert upstream.paths == ["/api/v1/projects"]


def test_probe_in_process_success_and_failure(temp_config, monkeypatch):
    from llm_toolbox import cli, registry

    cfg = temp_config({"base_url": "https://woodpecker.example", "token": "tok"})
    monkeypatch.setenv("WOODPECKER_MCP_CONFIG", str(cfg))
    result = cli._probe(registry.get("woodpecker"))
    assert result["ok"] is True, result
    assert "woodpecker_orgs" in result["tools"]
    bad = registry.ServerSpec(name="missing", module="llm_toolbox.servers.missing", extra="")
    failed = cli._probe(bad)
    assert failed["ok"] is False
    assert "initialize timed out" in failed["error"]
