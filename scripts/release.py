#!/usr/bin/env python3
"""Single-source version and release helper for llm-toolbox.

Source of truth: ``__version__`` in ``src/llm_toolbox/__init__.py``.
Derived: plugin/marketplace/package versions, the plugin image pins, pi-mcp.json,
README version cells, buildx tags in ``.woodpecker/build.yaml`` and the
storyboard-video skill's ``metadata.version`` / ``requires-mcp`` frontmatter.

  release.py check             fail if any derived file is stale (no writes)
  release.py bump [LEVEL]      bump the source version (patch|minor|major) and rewrite derived files
  release.py tag               create the local vX.Y.Z git tag (never pushes)
  release.py publish [--dry-run]
                               build the two image targets and publish the package to Forgejo
                               (not run by CI; never pushes from tests)
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION_SOURCE = "src/llm_toolbox/__init__.py"
PLUGIN = ".claude-plugin/plugin.json"
MARKET = ".claude-plugin/marketplace.json"
PACKAGE = "package.json"
PI_MCP = "pi-mcp.json"
BUILD = ".woodpecker/build.yaml"
README = "README.md"
SKILL = "skills/storyboard-video/SKILL.md"

IMAGE_REPO = "harbor.bzd.gg/bzd/llm-toolbox"
IMAGE_TARGETS = ("slim", "whatsapp", "audio", "media")
FORGEJO_PYPI = "https://git.bzd.gg/api/packages/BZD/pypi"
PYPI_NAME = "llm-toolbox"

VERSION_RE = re.compile(r'^__version__ = "(\d+\.\d+\.\d+)"', re.M)
JSON_VERSION = re.compile(r'^(  "version": ")[^"]+(")', re.M)
VERSION_CELL = re.compile(r"`\d+\.\d+\.\d+`")
TAGGED_VERSION = re.compile(r"(?<![\w.-])(slim|whatsapp|audio|media)-\d+\.\d+\.\d+")


def current_version(root: Path = ROOT) -> str:
    text = (root / VERSION_SOURCE).read_text()
    match = VERSION_RE.search(text)
    if match is None:
        raise RuntimeError(f"no __version__ in {VERSION_SOURCE}")
    return match[1]


def bump(version: str, level: str = "patch") -> str:
    major, minor, patch = (int(x) for x in version.split("."))
    if level == "major":
        return f"{major + 1}.0.0"
    if level == "minor":
        return f"{major}.{minor + 1}.0"
    if level == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise ValueError(f"unknown bump level: {level}")


def set_json_version(text: str, version: str) -> str:
    new, count = JSON_VERSION.subn(rf"\g<1>{version}\2", text, count=1)
    if count != 1:
        raise RuntimeError("no top-level \"version\" field to update")
    return new


def readme_versions(text: str, version: str) -> str:
    """Rewrite the backticked package version on rows that name the image repo."""
    out: list[str] = []
    for line in text.splitlines(keepends=True):
        if IMAGE_REPO in line:
            line = VERSION_CELL.sub(f"`{version}`", line, count=1)
        out.append(line)
    return "".join(out)


def build_tags(text: str, version: str) -> str:
    """Keep the versioned buildx tags (slim/whatsapp/audio/media-X.Y.Z) in sync."""
    return TAGGED_VERSION.sub(lambda m: f"{m[1]}-{version}", text)


def frontmatter_set(text: str, key: str, value: str) -> str:
    """Set ``metadata.<key>`` in a SKILL.md frontmatter."""
    end = text.index("\n---", 4)
    fm, rest = text[:end], text[end:]
    line = f'  {key}: "{value}"'
    if re.search(rf"^  {key}: .*$", fm, re.M):
        fm = re.sub(rf"^  {key}: .*$", line, fm, flags=re.M)
    elif re.search(r"^metadata:\s*$", fm, re.M):
        fm = re.sub(r"^(metadata:\s*)$", rf"\1\n{line}", fm, count=1, flags=re.M)
    else:
        fm += f"\nmetadata:\n{line}"
    return fm + rest


def skill_metadata(text: str, version: str) -> str:
    major_minor = ".".join(version.split(".")[:2])
    out = frontmatter_set(text, "version", version)
    return frontmatter_set(out, "requires-mcp", f"{PYPI_NAME} {major_minor}")


def quote(arg: str) -> str:
    return f'"{arg}"' if "${" in arg or "$(" in arg else shlex.quote(arg)


def real_argv(entry: dict) -> list[str]:
    """The command that actually runs: after ``--`` when lazy-wrapped, else command+args."""
    args = [str(a) for a in entry.get("args", [])]
    if "--" in args:
        return args[args.index("--") + 1 :]
    return [str(entry["command"]), *args]


def pi_mcp(plugin: dict) -> dict:
    """Pi expands no shell variables in args, so run docker through ``sh -c``."""
    servers = {}
    for name, entry in plugin["mcpServers"].items():
        argv = real_argv(entry)
        # The image user is not the host user, so a 0600 config mount is unreadable without --user.
        # whatsapp is skipped: it writes a /data volume whose ownership is not the host user's.
        if name != "whatsapp" and argv[:2] == ["docker", "run"] and "--rm" in argv and any("/config/config.json" in a for a in argv):
            argv[argv.index("--rm") + 1 : argv.index("--rm") + 1] = ["--user", "$(id -u):$(id -g)"]
        cmd = " ".join(quote(a) for a in argv)
        servers[name] = {"command": "sh", "args": ["-c", f"exec {cmd}"]}
    return {"mcpServers": servers}


def derived_files(root: Path, version: str) -> dict[str, str]:
    """Desired contents of every derived file for ``version``."""
    files: dict[str, str] = {}
    plugin_text = set_json_version((root / PLUGIN).read_text(), version)
    files[PLUGIN] = plugin_text
    for rel in (MARKET, PACKAGE):
        files[rel] = set_json_version((root / rel).read_text(), version)
    files[PI_MCP] = json.dumps(pi_mcp(json.loads(plugin_text)), indent=2) + "\n"
    files[README] = readme_versions((root / README).read_text(), version)
    files[BUILD] = build_tags((root / BUILD).read_text(), version)
    for md in sorted((root / "skills").glob("*/SKILL.md")):
        text = md.read_text()
        if "requires-mcp:" in text:
            rel = md.relative_to(root).as_posix()
            files[rel] = skill_metadata(text, version)
    return files


def check(root: Path = ROOT) -> list[str]:
    version = current_version(root)
    stale = []
    for rel, wanted in derived_files(root, version).items():
        path = root / rel
        if not path.is_file() or path.read_text() != wanted:
            stale.append(rel)
    return stale


def write_bump(root: Path, level: str) -> list[str]:
    old = current_version(root)
    new = bump(old, level)
    source = root / VERSION_SOURCE
    text = source.read_text()
    updated = VERSION_RE.sub(f'__version__ = "{new}"', text, count=1)
    if updated == text:
        raise RuntimeError(f"could not update version in {VERSION_SOURCE}")
    source.write_text(updated)
    files = derived_files(root, new)
    written = [VERSION_SOURCE]
    for rel, wanted in files.items():
        path = root / rel
        if not path.is_file() or path.read_text() != wanted:
            path.write_text(wanted)
            written.append(rel)
    return written


def tag(root: Path = ROOT) -> None:
    version = current_version(root)
    subprocess.run(
        ["git", "tag", "-a", f"v{version}", "-m", f"Release v{version}"],
        cwd=root,
        check=True,
    )


def publish(root: Path = ROOT, *, dry_run: bool = False) -> list[list[str]]:
    version = current_version(root)
    commands: list[list[str]] = []
    for target in IMAGE_TARGETS:
        commands.append(
            [
                "docker", "buildx", "build",
                "--platform", "linux/amd64",
                "--provenance=false",
                "--target", target,
                "-t", f"{IMAGE_REPO}:{target}",
                "-t", f"{IMAGE_REPO}:{target}-{version}",
                "--push",
                ".",
            ]
        )
    commands.append(["uv", "build"])
    commands.append(["uv", "publish", "--publish-url", FORGEJO_PYPI])
    for command in commands:
        if dry_run:
            print(" ".join(shlex.quote(c) for c in command))
        else:
            subprocess.run(command, cwd=root, check=True)
    return commands


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="llm-toolbox release helper")
    parser.add_argument("mode", choices=("check", "bump", "tag", "publish"), nargs="?", default="check")
    parser.add_argument("level", choices=("patch", "minor", "major"), nargs="?", default="patch")
    parser.add_argument("--dry-run", action="store_true", help="print publish commands without running them")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.mode == "check":
        stale = check(ROOT)
        for rel in stale:
            print(f"stale: {rel} (run scripts/release.py bump && commit)")
        return 1 if stale else 0
    if args.mode == "bump":
        written = write_bump(ROOT, args.level)
        print("release.py updated:", ", ".join(written))
        return 0
    if args.mode == "tag":
        tag(ROOT)
        return 0
    if args.mode == "publish":
        publish(ROOT, dry_run=args.dry_run)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
