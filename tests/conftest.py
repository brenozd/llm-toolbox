from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest


def _clean_env(env: dict[str, str] | None = None) -> dict[str, str]:
    full = {k: v for k, v in os.environ.items() if not k.endswith("_MCP_CONFIG")}
    full.update(env or {})
    return full


@pytest.fixture
def temp_config(tmp_path):
    def make(data, filename: str = "config.json"):
        path = tmp_path / filename
        text = data if isinstance(data, str) else json.dumps(data)
        path.write_text(text)
        return path

    return make


@pytest.fixture
def run_cli():
    def run(*args: str, env: dict[str, str] | None = None, timeout: float = 60.0):
        return subprocess.run(
            [sys.executable, "-m", "llm_toolbox", *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=_clean_env(env),
            check=False,
        )

    return run


@pytest.fixture
def stdio_session():
    def session(name: str, env: dict[str, str] | None = None, timeout: float = 30.0):
        proc = subprocess.Popen(
            [sys.executable, "-m", "llm_toolbox", "mcp", "start", name],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=_clean_env(env),
        )
        lines: queue.Queue = queue.Queue()
        errors: list[str] = []
        threading.Thread(target=lambda: [lines.put(line) for line in proc.stdout], daemon=True).start()
        threading.Thread(target=lambda: [errors.append(line) for line in proc.stderr], daemon=True).start()
        deadline = time.monotonic() + timeout
        responses = []

        def send(msg: dict) -> None:
            proc.stdin.write(json.dumps(msg) + "\n")
            proc.stdin.flush()

        def wait_for(rid: int) -> None:
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise AssertionError(f"timeout waiting for id={rid}; stderr={''.join(errors)}")
                try:
                    line = lines.get(timeout=min(left, 0.2))
                except queue.Empty:
                    if proc.poll() is not None:
                        raise AssertionError(
                            f"server exited before answering id={rid}; stderr={''.join(errors)}"
                        ) from None
                    continue
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if isinstance(msg, dict) and msg.get("id") == rid:
                    responses.append(msg)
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
            send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            wait_for(2)
        finally:
            try:
                proc.stdin.close()
            except OSError:
                pass
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
        result = SimpleNamespace(returncode=proc.returncode, stderr="".join(errors))
        return responses, result

    return session
