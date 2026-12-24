#!/usr/bin/env python3
"""Validate plugin structure: SKILL.md frontmatter, JSON config, docker entries and docs."""

from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

# A `-exec` entry is the same image as its base entry, only allowed to run
# commands: it sets STORYBOARD_ALLOW_EXEC=1 and drops the network.
EXEC_SUFFIX = "-exec"
EXEC_FLAG = ("-e", "STORYBOARD_ALLOW_EXEC=1")
EXEC_NETWORK = ("--network", "none")
# The only other args allowed to differ between an entry and its `-exec` twin:
# the base has network (add-host) and the exec twin needs SETGID to drop privs.
EXEC_ONLY_ARGS = (EXEC_FLAG, EXEC_NETWORK, ("--cap-add", "SETGID"))
BASE_ONLY_ARGS = (("--add-host=host.docker.internal:host-gateway",),)

IMAGE_REPO = "harbor.bzd.gg/bzd/llm-toolbox"
IMAGE_RE = re.compile(r"^harbor\.bzd\.gg/bzd/llm-toolbox:([A-Za-z0-9._-]+)$")
TAG_RE = re.compile(r"^(slim|whatsapp|audio|media)(?:-(\d+\.\d+\.\d+))?$")
IMAGE_TARGETS = ("slim", "whatsapp", "audio", "media")
LAZY_COMMAND = "llm-toolbox"
# Each server's extra lives in exactly one target; the light servers share `slim`.
SERVER_TARGETS = {
    "storyboard-video": "media",
    "whatsapp": "whatsapp",
    "audio-transcribe": "audio",
}
PACKAGE_VERSION = re.compile(r'^__version__ = "(\d+\.\d+\.\d+)"', re.M)


def real_argv(entry: dict) -> list[str]:
    """The command line that actually runs: what follows `--` if present, else [command, *args]."""
    args = [str(a) for a in entry.get("args", [])]
    if "--" in args:
        return args[args.index("--") + 1 :]
    return [str(entry.get("command", "")), *args]


def check_lazy_entry(name: str, entry: dict) -> list[str]:
    """Validate the host lazy-wrapper form, if the entry uses one.

    Accepted forms:
      {"command": "llm-toolbox", "args": ["mcp", "start", <server>, "--lazy", "--", "docker", ...]}
      {"command": "docker", "args": ["run", ...]}  (direct docker run)
    """
    base_name = name.removesuffix(EXEC_SUFFIX)
    command = str(entry.get("command", ""))
    args = [str(a) for a in entry.get("args", [])]
    if command == "docker":
        if "--" in args:
            return [f"  ✗ MCP server '{name}' docker entry must not contain '--'"]
        return []
    if command != LAZY_COMMAND:
        return [
            f"  ✗ MCP server '{name}' runs unsupported command {command!r}; "
            f"expected {LAZY_COMMAND!r} or 'docker'"
        ]
    if "--" not in args:
        return [f"  ✗ MCP server '{name}' lazy wrapper has no '--' before the docker command"]
    split = args.index("--")
    head, tail = args[:split], args[split + 1 :]
    errors: list[str] = []
    expected_text = f"mcp start {base_name} --lazy"
    expected = expected_text.split()
    if head != expected:
        errors.append(
            f"  ✗ MCP server '{name}' lazy wrapper must be '{expected_text}' (got {' '.join(head)!r})"
        )
    if not tail:
        errors.append(f"  ✗ MCP server '{name}' lazy wrapper has nothing after '--' to run")
    elif tail[:2] != ["docker", "run"]:
        errors.append(f"  ✗ MCP server '{name}' lazy wrapper must run docker run after '--'")
    if not errors:
        errors.append(f"  ✓ MCP server '{name}' runs the lazy shim with 'mcp start {base_name} --lazy'")
    return errors


def _has_arg(tokens: list[str], arg: tuple[str, ...]) -> bool:
    """True if `arg` is in `tokens`, as tokens or as its joined `-e=X` form."""
    return _strip_arg(tokens, arg) is not None


def _strip_arg(tokens: list[str], arg: tuple[str, ...]) -> list[str] | None:
    """Drop one occurrence of `arg` from `tokens`; None if absent."""
    n = len(arg)
    for i in range(len(tokens) - n + 1):
        if tuple(tokens[i : i + n]) == arg:
            return tokens[:i] + tokens[i + n :]
    joined = "=".join(arg)
    if joined in tokens:
        i = tokens.index(joined)
        return tokens[:i] + tokens[i + 1 :]
    return None


def _check_exec_twin(
    name: str,
    base_name: str,
    base_declared: bool,
    exec_argv: list[str],
    base_argv: list[str],
    exec_options: list[str],
    base_options: list[str],
    exec_image: str,
    base_image: str,
) -> list[str]:
    """Check the invariant: same image, STORYBOARD_ALLOW_EXEC=1 and --network none."""
    errors = []
    if not base_declared:
        errors.append(f"  ✗ MCP server '{name}' has no base entry '{base_name}'")
    if not _has_arg(exec_options, EXEC_FLAG):
        errors.append(f"  ✗ MCP server '{name}' missing '-e STORYBOARD_ALLOW_EXEC=1'")
    if not _has_arg(exec_options, EXEC_NETWORK):
        errors.append(f"  ✗ MCP server '{name}' missing '--network none'")
    if exec_image != base_image:
        errors.append(
            f"  ✗ MCP server '{name}' image '{exec_image}' != '{base_name}' image '{base_image}'"
        )

    exec_rest, base_rest = list(exec_options), list(base_options)
    for arg in EXEC_ONLY_ARGS:
        stripped = _strip_arg(exec_rest, arg)
        if stripped is not None:
            exec_rest = stripped
    for arg in BASE_ONLY_ARGS:
        stripped = _strip_arg(base_rest, arg)
        if stripped is not None:
            base_rest = stripped
    exec_counts, base_counts = collections.Counter(exec_rest), collections.Counter(base_rest)
    extra = list((exec_counts - base_counts).elements())
    missing = list((base_counts - exec_counts).elements())
    if extra or missing:
        errors.append(f"  ✗ MCP server '{name}' args drift from '{base_name}': extra={extra} missing={missing}")
    if not errors:
        errors.append(f"  ✓ MCP server '{name}' is '{base_name}' + STORYBOARD_ALLOW_EXEC=1, no network")
    return errors


def check_docker_entry(name: str, entry: dict) -> tuple[list[str], list[str] | None, str | None]:
    """Validate a real docker argv and return (errors, options, image)."""
    argv = real_argv(entry)
    base_name = name.removesuffix(EXEC_SUFFIX)
    errors: list[str] = []
    if argv[:2] != ["docker", "run"]:
        return [f"  ✗ MCP server '{name}' must run a docker command (got {argv[:2]})"], None, None
    image_index = next((i for i, token in enumerate(argv) if IMAGE_RE.match(token)), None)
    if image_index is None:
        return [f"  ✗ MCP server '{name}' must use {IMAGE_REPO}:{'|'.join(IMAGE_TARGETS)}"], None, None
    image = argv[image_index]
    tag = image.split(":", 1)[1]
    match = TAG_RE.match(tag)
    if match is None:
        errors.append(
            f"  ✗ MCP server '{name}' image tag {tag!r} must be {'|'.join(IMAGE_TARGETS)} optionally -X.Y.Z"
        )
    else:
        target = match[1]
        expected = SERVER_TARGETS.get(base_name, "slim")
        if target != expected:
            errors.append(f"  ✗ MCP server '{name}' must use the {expected} target (got {tag})")
    command = argv[image_index + 1 :]
    expected_command = ["mcp", "start", base_name]
    if command != expected_command:
        errors.append(
            f"  ✗ MCP server '{name}' container command must be {expected_command!r} (got {command!r})"
        )
    options = argv[2:image_index]
    if not name.endswith(EXEC_SUFFIX) and any("STORYBOARD_ALLOW_EXEC" in a for a in options):
        errors.append(f"  ✗ MCP server '{name}' must not set STORYBOARD_ALLOW_EXEC")
    return errors, options, image


def check_yaml_frontmatter(md_path: Path, expected_name: str) -> list[str]:
    """Validate YAML frontmatter: exists, has required keys, name matches dir."""
    errors = []
    try:
        content = md_path.read_text()
    except Exception as e:  # noqa: BLE001
        return [f"  ✗ Cannot read: {e}"]

    lines = content.split("\n")
    if not lines[0].startswith("---"):
        errors.append("  ✗ No frontmatter (missing opening ---)")
        return errors

    fm_end = None
    for i, line in enumerate(lines[1:], 1):
        if line.startswith("---"):
            fm_end = i
            break
    if fm_end is None:
        errors.append("  ✗ Frontmatter not closed (missing closing ---)")
        return errors

    fm_lines = lines[1:fm_end]
    found_name = None
    found_desc = False
    for line in fm_lines:
        if line.startswith("name:"):
            found_name = line.split("name:", 1)[1].strip()
        elif line.startswith("description:"):
            found_desc = True
    if found_name is None:
        errors.append("  ✗ Missing 'name:' in frontmatter")
    elif found_name != expected_name:
        errors.append(f"  ✗ name '{found_name}' doesn't match dir '{expected_name}'")
    if not found_desc:
        errors.append("  ✗ Missing 'description:' in frontmatter")
    if not errors:
        errors.append("  ✓ Valid frontmatter")
    return errors


def check_json_file(json_path: Path) -> list[str]:
    """Validate JSON syntax."""
    try:
        json.loads(json_path.read_text())
        return ["  ✓ Valid JSON"]
    except json.JSONDecodeError as e:
        return [f"  ✗ Invalid JSON: {e}"]
    except Exception as e:  # noqa: BLE001
        return [f"  ✗ Cannot read: {e}"]


def _package_version(root: Path) -> str | None:
    path = root / "src" / "llm_toolbox" / "__init__.py"
    if not path.is_file():
        return None
    match = PACKAGE_VERSION.search(path.read_text())
    return match[1] if match else None


def check_mcp_versions(root: Path, plugin_data: dict) -> list[str]:
    """A skill's `metadata.requires-mcp: "llm-toolbox <major.minor>"` must match the package version."""
    del plugin_data  # image refs/targets are validated per entry; kept for API stability
    errors: list[str] = []
    version = _package_version(root)
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        return errors
    for md in sorted(skills_dir.glob("*/SKILL.md")):
        match = re.search(r'^\s+requires-mcp:\s*"?([\w-]+) (\d+\.\d+)"?\s*$', md.read_text(), re.M)
        if not match:
            continue
        name, prefix = match.groups()
        label = f"Skill '{md.parent.name}' requires {name} {prefix}"
        if version is None:
            errors.append(f"  ✗ {label}: no package version in src/llm_toolbox/__init__.py")
            continue
        if name != "llm-toolbox":
            errors.append(f"  ✗ {label}: the single package is 'llm-toolbox'")
            continue
        if not version.startswith(prefix + "."):
            errors.append(f"  ✗ {label}, but the package is {version}")
        else:
            errors.append(f"  ✓ {label} = {version}")
    return errors


def check_readme(root: Path, plugin_data: dict) -> list[str]:
    """README.md must link every shipped server (`docs/servers/<key>`) and every skill (`skills/<dir>`)."""
    readme = root / "README.md"
    if not readme.is_file():
        return [f"  ✗ README.md not found at {readme}"]
    text = readme.read_text()
    errors: list[str] = []
    keys = plugin_data.get("mcpServers", {})
    names = sorted({n.removesuffix(EXEC_SUFFIX) for n in keys})
    for name in names:
        if not re.search(rf"docs/servers/{re.escape(name)}(?![\w-])", text):
            errors.append(f"  ✗ README.md does not link 'docs/servers/{name}'")
    skills = sorted(p.name for p in (root / "skills").iterdir() if p.is_dir()) if (root / "skills").is_dir() else []
    for name in skills:
        if not re.search(rf"skills/{re.escape(name)}(?![\w-])", text):
            errors.append(f"  ✗ README.md does not link 'skills/{name}'")
    if IMAGE_REPO not in text:
        errors.append(f"  ✗ README.md does not name the image repo '{IMAGE_REPO}'")
    if not errors:
        errors.append(f"  ✓ README.md lists all {len(names)} servers and {len(skills)} skills")
    return errors


def check_references(plugin_json: Path, marketplace_json: Path) -> list[str]:
    """Verify skills, servers, commands referenced in JSONs exist on disk."""
    del marketplace_json
    errors: list[str] = []
    root = plugin_json.parent.parent
    skills_dir = root / "skills"
    docs_dir = root / "docs" / "servers"
    try:
        plugin_data = json.loads(plugin_json.read_text())
    except Exception as e:  # noqa: BLE001
        return [f"  ✗ Cannot parse plugin.json: {e}"]

    parsed: dict[str, tuple[list[str], str]] = {}
    mcp_servers = plugin_data.get("mcpServers", {})
    for server_name, entry in mcp_servers.items():
        base_name = server_name.removesuffix(EXEC_SUFFIX)
        is_exec = server_name.endswith(EXEC_SUFFIX)
        doc_path = docs_dir / f"{base_name}.md"
        if doc_path.is_file():
            errors.append(f"  ✓ MCP server '{server_name}' exists")
        else:
            errors.append(f"  ✗ MCP server '{server_name}' not found in docs/servers/")
        errors.extend(check_lazy_entry(server_name, entry))
        docker_errors, options, image = check_docker_entry(server_name, entry)
        errors.extend(docker_errors)
        if options is not None and image is not None:
            parsed[server_name] = (options, image)
        if is_exec:
            base_entry = mcp_servers.get(base_name)
            base_declared = base_entry is not None
            base_argv = real_argv(base_entry) if base_entry is not None else []
            base_parsed = parsed.get(base_name)
            if base_entry is not None and base_parsed is None:
                # base entry failed parsing above; avoid a duplicate cascade
                errors.append(f"  ✗ MCP server '{server_name}' base '{base_name}' is invalid")
                continue
            errors.extend(
                _check_exec_twin(
                    server_name,
                    base_name,
                    base_declared,
                    real_argv(entry),
                    base_argv,
                    options or [],
                    base_parsed[0] if base_parsed else [],
                    image or "",
                    base_parsed[1] if base_parsed else "",
                )
            )

    errors.extend(check_mcp_versions(root, plugin_data))

    desc = plugin_data.get("description", "")
    for skill_name in [
        "deep-clean", "doc-audit", "guided-build", "icon-search", "image",
        "music-search", "pr-opener", "refactor", "screencapture",
        "security-review", "security-review-binary-c", "security-review-containers",
        "security-review-kubernetes", "security-review-web-api",
        "tech-blog-post",
    ]:
        if re.search(rf"(?<![\w-]){re.escape(skill_name)}(?![\w-])", desc):
            skill_path = skills_dir / skill_name
            if not skill_path.is_dir():
                errors.append(f"  ✗ Skill '{skill_name}' referenced but not found")
            elif not (skill_path / "SKILL.md").exists():
                errors.append(f"  ✗ Skill '{skill_name}' dir exists but no SKILL.md")
            else:
                errors.append(f"  ✓ Skill '{skill_name}' exists with SKILL.md")

    if skills_dir.exists():
        for skill_dir in sorted(skills_dir.iterdir()):
            if skill_dir.is_dir() and not (skill_dir / "SKILL.md").exists():
                errors.append(f"  ✗ Skill '{skill_dir.name}' missing SKILL.md")

    errors.extend(check_readme(root, plugin_data))
    return errors


def main() -> None:
    """Run all validation checks."""
    root = Path(__file__).parent.parent
    skills_dir = root / "skills"
    plugin_json = root / ".claude-plugin" / "plugin.json"
    marketplace_json = root / ".claude-plugin" / "marketplace.json"

    print("=" * 60)
    print("PLUGIN VALIDATION")
    print("=" * 60)

    has_failures = False

    print("\n[SKILLS] Checking SKILL.md files...")
    if skills_dir.exists():
        for skill_dir in sorted(skills_dir.iterdir()):
            if skill_dir.is_dir():
                skill_md = skill_dir / "SKILL.md"
                print(f"\n  {skill_dir.name}/SKILL.md:")
                if not skill_md.exists():
                    print("    ✗ File not found")
                    has_failures = True
                else:
                    for err in check_yaml_frontmatter(skill_md, skill_dir.name):
                        print(err)
                        if "✗" in err:
                            has_failures = True

    print("\n[JSON] Checking plugin configuration...")
    print("\n  plugin.json:")
    for err in check_json_file(plugin_json):
        print(err)
        if "✗" in err:
            has_failures = True
    print("\n  marketplace.json:")
    for err in check_json_file(marketplace_json):
        print(err)
        if "✗" in err:
            has_failures = True

    print("\n[REFERENCES] Checking disk and README references...")
    for err in check_references(plugin_json, marketplace_json):
        print(err)
        if "✗" in err:
            has_failures = True

    print("\n" + "=" * 60)
    if has_failures:
        print("RESULT: ✗ FAILURES FOUND")
        sys.exit(1)
    print("RESULT: ✓ ALL CHECKS PASSED")
    sys.exit(0)


if __name__ == "__main__":
    main()
