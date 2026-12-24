from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from typing import IO

from . import __version__, config, registry
from .mcp import start as mcp_start
from .types import JsonObject

EXTRA_MODULES: dict[str, str | None] = {
    "actual": "actual",
    "whatsapp": "neonize",
    "audio": "transcribe_cpp",
    "ocr": "pypdfium2",
    "media": "playwright",
    "woodpecker": None,
    "vikunja": None,
}

PROBE_TIMEOUT = 20.0


def extra_installed(spec: registry.ServerSpec) -> bool:
    if not spec.extra:
        return True
    module = EXTRA_MODULES.get(spec.extra)
    if module is None:
        return True
    try:
        return importlib.util.find_spec(module) is not None
    except ImportError, ValueError:
        return False


def server_module_available(spec: registry.ServerSpec) -> bool:
    try:
        return importlib.util.find_spec(f"{spec.module}.server") is not None
    except ImportError, ValueError:
        return False


def config_state(spec: registry.ServerSpec) -> JsonObject:
    resolved = config.resolve(spec)
    return {
        "path": resolved.path,
        "exists": resolved.exists,
        "valid": resolved.valid,
        "error": resolved.error,
    }


def _pump(stream: IO[str], sink: Callable[[str], None]) -> None:
    for line in stream:
        sink(line)


def _set_daemon_thread(target: Callable[..., None], *args: object) -> None:
    threading.Thread(target=target, args=args, daemon=True).start()


def _wait_for_reply(
    lines: queue.Queue[str],
    proc: subprocess.Popen[str],
    rid: int,
    deadline: float,
) -> JsonObject | None:
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            return None
        try:
            line = lines.get(timeout=min(left, 0.2))
        except queue.Empty:
            if proc.poll() is not None:
                return None
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if isinstance(msg, dict) and msg.get("id") == rid:
            return msg
    return None


def _send_msg(stdin: IO[str], msg: JsonObject) -> None:
    stdin.write(json.dumps(msg) + "\n")
    stdin.flush()


def _probe_exchange(
    stdin: IO[str],
    proc: subprocess.Popen[str],
    lines: queue.Queue[str],
    deadline: float,
) -> JsonObject:
    _send_msg(
        stdin,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "llm-toolbox-doctor", "version": __version__},
            },
        },
    )
    if _wait_for_reply(lines, proc, 1, deadline) is None:
        msg = "initialize timed out"
        raise TimeoutError(msg)
    _send_msg(stdin, {"jsonrpc": "2.0", "method": "notifications/initialized"})
    _send_msg(stdin, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    reply = _wait_for_reply(lines, proc, 2, deadline)
    result = reply.get("result") if reply is not None else None
    if not isinstance(result, dict):
        msg = "tools/list failed"
        raise TimeoutError(msg)
    raw_tools = result.get("tools") or []
    tools = [t.get("name") for t in raw_tools if isinstance(t, dict)]
    return {"ok": True, "tools": tools}


def _probe(spec: registry.ServerSpec) -> JsonObject:
    resolved = config.resolve(spec)
    env = {**os.environ, **{k: v for k, v in spec.env_defaults.items() if k not in os.environ}}
    if spec.config_env and resolved.path:
        env[spec.config_env] = resolved.path
    try:
        # fixed argv: the current interpreter runs our own package entry point
        proc = subprocess.Popen(  # noqa: S603
            [sys.executable, "-m", "llm_toolbox", "mcp", "start", spec.name],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=env,
        )
    except OSError as exc:
        return {"ok": False, "error": str(exc)}
    try:
        stdin, stdout, stderr = proc.stdin, proc.stdout, proc.stderr
        if stdin is None or stdout is None or stderr is None:
            return {"ok": False, "error": "cannot open stdio pipes"}
        lines: queue.Queue[str] = queue.Queue()
        errors: list[str] = []
        _set_daemon_thread(_pump, stdout, lines.put)
        _set_daemon_thread(_pump, stderr, errors.append)
        deadline = time.monotonic() + PROBE_TIMEOUT
        try:
            return _probe_exchange(stdin, proc, lines, deadline)
        except (OSError, ValueError, TimeoutError) as exc:
            tail = [line.strip() for line in errors if line.strip()][-1:]
            return {"ok": False, "error": f"{exc}{': ' + tail[0] if tail else ''}"}
    finally:
        try:
            if proc.stdin is not None:
                proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


def _list_command(args: argparse.Namespace) -> int:
    rows: list[JsonObject] = []
    for spec in registry.SERVERS:
        state = config_state(spec)
        rows.append(
            {
                "name": spec.name,
                "module": spec.module,
                "extra": spec.extra,
                "extra_installed": extra_installed(spec),
                "lazy_idle_seconds": spec.lazy_idle_seconds,
                "config": state,
            }
        )
    if args.json:
        print(json.dumps(rows, indent=2))
        return 0
    for row in rows:
        installed = "yes" if row["extra_installed"] else "no"
        state = row["config"]
        error = state["error"] if isinstance(state, dict) else None
        status = "valid" if isinstance(state, dict) and state["valid"] else (error or "invalid")
        print(f"{row['name']}\textra={row['extra'] or '-'}:{installed}\tconfig={status}")
    return 0


def _start_command(args: argparse.Namespace, child: list[str]) -> int:
    try:
        spec = registry.get(args.name)
    except KeyError as exc:
        print(f"llm-toolbox: {exc.args[0]}", file=sys.stderr)
        return 2
    if child and not (args.lazy or args.refresh):
        print("llm-toolbox: child command after `--` requires --lazy", file=sys.stderr)
        return 2
    if args.lazy or args.refresh:
        return mcp_start.run_lazy(spec, refresh=args.refresh, child=child)
    if not extra_installed(spec):
        print(
            f"llm-toolbox: cannot start {spec.name}: extra '{spec.extra}' is not installed"
            " (use an image target that includes it, or install that extra)",
            file=sys.stderr,
        )
        return 1
    try:
        return mcp_start.run_server(spec)
    except Exception as exc:  # noqa: BLE001 - CLI boundary: report and fail
        print(f"llm-toolbox: cannot start {spec.name}: {exc}", file=sys.stderr)
        return 1


def _config_command(args: argparse.Namespace) -> int:
    try:
        spec = registry.get(args.name)
    except KeyError as exc:
        print(f"llm-toolbox: {exc.args[0]}", file=sys.stderr)
        return 2
    resolved = config.resolve(spec)
    print(
        json.dumps(
            {
                "name": spec.name,
                "path": resolved.path,
                "exists": resolved.exists,
                "valid": resolved.valid,
                "error": resolved.error,
                "config": resolved.redacted,
            },
            indent=2,
        )
    )
    return 0 if resolved.valid else 1


def _doctor_command(args: argparse.Namespace) -> int:
    entries: list[JsonObject] = []
    for spec in registry.SERVERS:
        entry: JsonObject = {
            "name": spec.name,
            "extra": spec.extra,
            "extra_installed": extra_installed(spec),
            "server_module": server_module_available(spec),
            "config": config_state(spec),
            "system_bins": {name: shutil.which(name) is not None for name in spec.system_bins},
        }
        if args.probe:
            entry["probe"] = _probe(spec)
        entries.append(entry)
    if args.json:
        print(json.dumps(entries, indent=2))
        return 0
    for entry in entries:
        state = entry["config"]
        config_text = (
            "valid"
            if isinstance(state, dict) and state["valid"]
            else ((state["error"] if isinstance(state, dict) else None) or "invalid")
        )
        system_bins = entry["system_bins"]
        bins = " ".join(
            f"{k}={'ok' if v else 'missing'}" for k, v in (system_bins.items() if isinstance(system_bins, dict) else ())
        )
        line = (
            f"{entry['name']}\textra={entry['extra'] or '-'}:"
            f"{'yes' if entry['extra_installed'] else 'no'}"
            f"\tserver={'yes' if entry['server_module'] else 'no'}"
            f"\tconfig={config_text}"
        )
        if bins:
            line += f"\t{bins}"
        if args.probe:
            probe = entry["probe"]
            ok = isinstance(probe, dict) and probe.get("ok")
            error = probe.get("error") if isinstance(probe, dict) else None
            line += f"\tprobe={'ok' if ok else 'fail: ' + str(error)}"
        print(line)
    return 0


def _login_command(args: argparse.Namespace) -> int:
    if args.name != "whatsapp":
        print(f"llm-toolbox: no login for {args.name!r}", file=sys.stderr)
        return 2
    try:
        module = importlib.import_module("llm_toolbox.servers.whatsapp.cli")
        return int(module.run_login(module.load_config()))
    except Exception as exc:  # noqa: BLE001 - CLI boundary
        print(f"llm-toolbox: login {args.name}: {exc}", file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="llm-toolbox", description="MCP servers and tools in one package.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    mcp = sub.add_parser("mcp", help="list or start MCP servers")
    mcp_sub = mcp.add_subparsers(dest="mcp_command", required=True)
    lst = mcp_sub.add_parser("list", help="list servers, extras and config state")
    lst.add_argument("--json", action="store_true")
    st = mcp_sub.add_parser("start", help="run a server over stdio")
    st.add_argument("name")
    st.add_argument("--lazy", action="store_true", help="serve cached metadata and spawn on first use")
    st.add_argument("--refresh", action="store_true", help="spawn once, rewrite the lazy cache and exit")

    cfg = sub.add_parser("config", help="show a server's resolved config")
    cfg.add_argument("name")

    doc = sub.add_parser("doctor", help="check extras, config and system binaries")
    doc.add_argument("--json", action="store_true")
    doc.add_argument("--probe", action="store_true", help="run a stdio initialize+tools/list probe")

    login = sub.add_parser("login", help="pair a device-based server")
    login.add_argument("name")
    return parser


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    child: list[str] = []
    if "--" in raw:
        split = raw.index("--")
        raw, child = raw[:split], raw[split + 1 :]
    parser = build_parser()
    args = parser.parse_args(raw)
    if args.command == "mcp":
        if args.mcp_command == "list":
            return _list_command(args)
        return _start_command(args, child)
    if child:
        parser.error("unexpected arguments after `--`")
    if args.command == "config":
        return _config_command(args)
    if args.command == "doctor":
        return _doctor_command(args)
    if args.command == "login":
        return _login_command(args)
    parser.error(f"unknown command: {args.command}")
    return 2
