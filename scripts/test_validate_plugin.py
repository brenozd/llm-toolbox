#!/usr/bin/env python3
"""Tests for validate-plugin.py and release.py in the single-package llm-toolbox tree.

Covers the `-exec` MCP entry invariant, the lazy-wrapper form, the single image
repository/targets, skill/package version linkage and the release derived files.
Run with `python3 scripts/test_validate_plugin.py`.
"""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).parent
VALIDATE = SCRIPTS / "validate-plugin.py"
RELEASE = SCRIPTS / "release.py"
ROOT = SCRIPTS.parent
IMAGE_REPO = "harbor.bzd.gg/bzd/llm-toolbox"
IMAGE = f"{IMAGE_REPO}:media"

BASE_ARGS = [
    "run", "-i", "--rm", "--cap-drop", "ALL",
    "--security-opt", "no-new-privileges", "--read-only",
    "--tmpfs", "/tmp:rw,exec", "--tmpfs", "/root", "--pids-limit", "256",
    "--add-host=host.docker.internal:host-gateway",
    "-v", "${PWD}:/repo:ro", "-v", "storyboard-video-work:/work",
    "-v", "${HOME}/.cache/storyboard-video/music:/music:ro",
    "-v", "${HOME}/.cache/storyboard-video/sfx:/sfx:ro",
    IMAGE, "mcp", "start", "storyboard-video",
]

EXEC_ARGS = [
    "run", "-i", "--rm", "--network", "none", "--cap-drop", "ALL",
    "--cap-add", "SETGID",
    "--security-opt", "no-new-privileges", "--read-only",
    "--tmpfs", "/tmp:rw,exec", "--pids-limit", "256", "--tmpfs", "/root",
    "-e", "STORYBOARD_ALLOW_EXEC=1",
    "-v", "${PWD}:/repo:ro", "-v", "storyboard-video-work:/work",
    "-v", "${HOME}/.cache/storyboard-video/music:/music:ro",
    "-v", "${HOME}/.cache/storyboard-video/sfx:/sfx:ro",
    IMAGE, "mcp", "start", "storyboard-video",
]


def load_module(path=VALIDATE, name="validate_plugin"):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def replace_image(args, image):
    out = list(args)
    i = next(i for i, a in enumerate(out) if a.startswith(IMAGE_REPO + ":") or "mcp:" in a)
    out[i] = image
    return out


class ReferencesTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        (self.root / ".claude-plugin").mkdir()
        (self.root / "docs" / "servers").mkdir(parents=True)
        self.marketplace = self.root / ".claude-plugin" / "marketplace.json"
        self.marketplace.write_text("{}")

    @staticmethod
    def wrap(name, args):
        server = name.removesuffix("-exec")
        return {
            "command": "llm-toolbox",
            "args": ["mcp", "start", server, "--lazy", "--", "docker", *args],
        }

    @staticmethod
    def wrap_server(server, args):
        return {
            "command": "llm-toolbox",
            "args": ["mcp", "start", server, "--lazy", "--", "docker", *args],
        }

    def check(self, mcp_servers, doc_names=("storyboard-video",), readme=None,
              description="", skill_dirs=()):
        for name in doc_names:
            (self.root / "docs" / "servers" / f"{name}.md").write_text(f"# {name}\n")
        for name in skill_dirs:
            skill = self.root / "skills" / name
            skill.mkdir(parents=True, exist_ok=True)
            (skill / "SKILL.md").write_text(f"---\nname: {name}\ndescription: d\n---\n")
        entries = {
            name: (entry if isinstance(entry, dict) else {"command": "docker", "args": list(entry)})
            for name, entry in mcp_servers.items()
        }
        plugin = {"name": "test", "description": description, "mcpServers": entries}
        plugin_json = self.root / ".claude-plugin" / "plugin.json"
        plugin_json.write_text(json.dumps(plugin))
        keys = sorted({n.removesuffix("-exec") for n in entries})
        if readme is None:
            readme = "".join(f"- [`docs/servers/{k}`](docs/servers/{k}.md)\n" for k in keys)
            readme += "".join(f"- [`skills/{s}`](skills/{s}/)\n" for s in skill_dirs)
            readme += f"Image: `{IMAGE_REPO}` version `0.1.0`\n"
        (self.root / "README.md").write_text(readme)
        return self.mod.check_references(plugin_json, self.marketplace)

    @staticmethod
    def failures(messages):
        return [m for m in messages if "✗" in m]

    # --- good cases -------------------------------------------------------

    def test_good_exec_pair_passes(self):
        messages = self.check({
            "storyboard-video": BASE_ARGS,
            "storyboard-video-exec": EXEC_ARGS,
        })
        self.assertEqual(self.failures(messages), [])
        self.assertIn("  ✓ MCP server 'storyboard-video-exec' exists", messages)

    def test_joined_flag_form_also_accepted(self):
        exec_args = list(EXEC_ARGS)
        i = exec_args.index("--network")
        exec_args[i:i + 2] = ["--network=none"]
        messages = self.check({"storyboard-video": BASE_ARGS, "storyboard-video-exec": exec_args})
        self.assertEqual(self.failures(messages), [])

    def test_plain_entry_passes(self):
        messages = self.check({"storyboard-video": BASE_ARGS})
        self.assertEqual(self.failures(messages), [])

    def test_wrapped_exec_pair_passes(self):
        messages = self.check({
            "storyboard-video": self.wrap("storyboard-video", BASE_ARGS),
            "storyboard-video-exec": self.wrap("storyboard-video-exec", EXEC_ARGS),
        })
        self.assertEqual(self.failures(messages), [])
        self.assertIn(
            "  ✓ MCP server 'storyboard-video' runs the lazy shim with 'mcp start storyboard-video --lazy'",
            messages,
        )

    def test_whatsapp_and_audio_entries_use_their_targets(self):
        wa = ["run", "-i", "--rm", f"{IMAGE_REPO}:whatsapp", "mcp", "start", "whatsapp"]
        au = ["run", "-i", "--rm", f"{IMAGE_REPO}:audio", "mcp", "start", "audio-transcribe"]
        messages = self.check(
            {"whatsapp": self.wrap("whatsapp", wa), "audio-transcribe": self.wrap("audio-transcribe", au)},
            doc_names=("whatsapp", "audio-transcribe"),
        )
        self.assertEqual(self.failures(messages), [])

    def test_slim_entry_for_non_storyboard_server_passes(self):
        args = ["run", "-i", "--rm", "-v", "${HOME}/x.json:/config/config.json:ro",
                f"{IMAGE_REPO}:slim", "mcp", "start", "vikunja"]
        messages = self.check({"vikunja": self.wrap("vikunja", args)}, doc_names=("vikunja",))
        self.assertEqual(self.failures(messages), [])

    # --- lazy wrapper / docker entry failures -----------------------------

    def test_unknown_wrapper_command_fails(self):
        entry = {"command": "python3", "args": ["scripts/old-shim.py", "--name", "storyboard-video", "--", "docker", *BASE_ARGS]}
        messages = self.check({"storyboard-video": entry})
        self.assertTrue(any("unsupported command" in m and "✗" in m for m in messages), messages)

    def test_wrapper_name_mismatch_fails(self):
        messages = self.check({"storyboard-video": self.wrap_server("wrong", BASE_ARGS)})
        self.assertTrue(any("mcp start storyboard-video --lazy" in m and "✗" in m for m in messages), messages)

    def test_wrapper_without_double_dash_fails(self):
        entry = self.wrap("storyboard-video", BASE_ARGS)
        entry["args"].remove("--")
        messages = self.check({"storyboard-video": entry})
        self.assertTrue(any("no '--'" in m and "✗" in m for m in messages), messages)

    def test_wrapper_must_be_lazy(self):
        entry = self.wrap("storyboard-video", BASE_ARGS)
        entry["args"].remove("--lazy")
        messages = self.check({"storyboard-video": entry})
        self.assertTrue(any("mcp start storyboard-video --lazy" in m and "✗" in m for m in messages), messages)

    def test_old_image_repository_fails(self):
        args = replace_image(BASE_ARGS, "harbor.bzd.gg/bzd/other-mcp:0.2.0")
        messages = self.check({"storyboard-video": args})
        self.assertTrue(any("harbor.bzd.gg/bzd/llm-toolbox:slim|whatsapp|audio|media" in m and "✗" in m for m in messages), messages)

    def test_wrong_target_fails(self):
        args = replace_image(BASE_ARGS, f"{IMAGE_REPO}:slim")
        messages = self.check({"storyboard-video": args})
        self.assertTrue(any("must use the media target" in m and "✗" in m for m in messages), messages)
        wa = ["run", "-i", "--rm", f"{IMAGE_REPO}:slim", "mcp", "start", "whatsapp"]
        messages = self.check({"whatsapp": self.wrap("whatsapp", wa)}, doc_names=("whatsapp",))
        self.assertTrue(any("must use the whatsapp target" in m and "✗" in m for m in messages), messages)

    def test_container_command_must_start_the_entry_server(self):
        args = list(BASE_ARGS)
        args[-1] = "actual-budget"
        messages = self.check({"storyboard-video": args})
        self.assertTrue(any("container command" in m and "✗" in m for m in messages), messages)

    def test_readme_must_link_every_server_doc(self):
        messages = self.check({"storyboard-video": BASE_ARGS}, readme="# nothing here\n")
        self.assertTrue(any("docs/servers/storyboard-video" in m and "✗" in m for m in messages), messages)

    def test_readme_skill_link_matches_whole_name(self):
        messages = self.check(
            {"storyboard-video": BASE_ARGS},
            readme=f"[web-api](skills/security-review-web-api/)\n{IMAGE_REPO}\n",
            skill_dirs=("security-review",),
        )
        self.assertTrue(any("skills/security-review" in m and "✗" in m for m in messages), messages)

    # --- skill names in the plugin description: whole-word matches only ---

    def test_description_skill_name_is_not_matched_by_a_longer_sibling(self):
        messages = self.check({"storyboard-video": BASE_ARGS},
                              description="skills: security-review-web-api.",
                              skill_dirs=("security-review-web-api",))
        self.assertEqual(self.failures(messages), [])
        self.assertNotIn("Skill 'security-review' referenced", "\n".join(messages))

    def test_description_skill_name_is_checked_on_its_own(self):
        messages = self.check({"storyboard-video": BASE_ARGS},
                              description="skills: security-review.",
                              skill_dirs=("security-review-web-api",))
        self.assertTrue(any("Skill 'security-review' referenced" in m and "✗" in m
                            for m in messages), messages)

    # --- bad cases --------------------------------------------------------

    def test_exec_twin_with_other_image_fails(self):
        exec_args = replace_image(EXEC_ARGS, f"{IMAGE_REPO}:slim")
        messages = self.check({"storyboard-video": BASE_ARGS, "storyboard-video-exec": exec_args})
        self.assertTrue(any("image" in m and "✗" in m for m in messages), messages)

    def test_exec_twin_without_allow_exec_fails(self):
        exec_args = list(EXEC_ARGS)
        i = exec_args.index("-e")
        del exec_args[i:i + 2]
        messages = self.check({"storyboard-video": BASE_ARGS, "storyboard-video-exec": exec_args})
        self.assertTrue(any("STORYBOARD_ALLOW_EXEC" in m and "✗" in m for m in messages), messages)

    def test_exec_twin_without_network_none_fails(self):
        exec_args = list(EXEC_ARGS)
        i = exec_args.index("--network")
        del exec_args[i:i + 2]
        messages = self.check({"storyboard-video": BASE_ARGS, "storyboard-video-exec": exec_args})
        self.assertTrue(any("--network none" in m and "✗" in m for m in messages), messages)

    def test_exec_entry_without_base_entry_fails(self):
        messages = self.check({"storyboard-video-exec": EXEC_ARGS}, doc_names=("storyboard-video",))
        self.assertTrue(any("no base entry" in m for m in messages), messages)

    def test_exec_twin_with_extra_flag_fails(self):
        exec_args = list(EXEC_ARGS)
        exec_args.insert(exec_args.index("--rm") + 1, "--privileged")
        messages = self.check({"storyboard-video": BASE_ARGS, "storyboard-video-exec": exec_args})
        self.assertTrue(any("drift" in m for m in messages), messages)

    def test_exec_twin_missing_base_flag_fails(self):
        exec_args = [a for a in EXEC_ARGS if a != "256"]
        messages = self.check({"storyboard-video": BASE_ARGS, "storyboard-video-exec": exec_args})
        self.assertTrue(any("drift" in m for m in messages), messages)

    def test_base_entry_setting_allow_exec_fails(self):
        base_args = list(BASE_ARGS)
        image_index = next(i for i, a in enumerate(base_args) if a.startswith(IMAGE_REPO + ":"))
        base_args[image_index:image_index] = ["-e", "STORYBOARD_ALLOW_EXEC=1"]
        messages = self.check({"storyboard-video": base_args})
        self.assertTrue(any("must not set STORYBOARD_ALLOW_EXEC" in m for m in messages), messages)

    def test_exec_twin_needs_its_server_document(self):
        messages = self.check(
            {"storyboard-video": BASE_ARGS, "storyboard-video-exec": EXEC_ARGS}, doc_names=()
        )
        self.assertTrue(any("not found in docs/servers/" in m for m in messages), messages)


class McpVersionTest(unittest.TestCase):
    def _run(self, requires="0.1", version="0.1.0"):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "src" / "llm_toolbox").mkdir(parents=True)
            (root / "src" / "llm_toolbox" / "__init__.py").write_text(
                f'__version__ = "{version}"\n')
            (root / "skills" / "s").mkdir(parents=True)
            (root / "skills" / "s" / "SKILL.md").write_text(
                f'---\nname: s\ndescription: d\nmetadata:\n  requires-mcp: "llm-toolbox {requires}"\n---\n')
            return load_module().check_mcp_versions(root, {})

    def test_matching_range_passes(self):
        self.assertFalse(any("✗" in m for m in self._run("0.1")))

    def test_skill_range_mismatch_fails(self):
        self.assertTrue(any("✗" in m for m in self._run("0.2")))

    def test_non_package_requirement_fails(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "src" / "llm_toolbox").mkdir(parents=True)
            (root / "src" / "llm_toolbox" / "__init__.py").write_text('__version__ = "0.1.0"\n')
            (root / "skills" / "s").mkdir(parents=True)
            (root / "skills" / "s" / "SKILL.md").write_text(
                '---\nname: s\ndescription: d\nmetadata:\n  requires-mcp: "old-mcp 0.1"\n---\n')
            messages = load_module().check_mcp_versions(root, {})
            self.assertTrue(any("llm-toolbox" in m and "✗" in m for m in messages), messages)


class RepoTreeTest(unittest.TestCase):
    def test_repo_plugin_json_passes(self):
        result = subprocess.run([sys.executable, str(VALIDATE)], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ALL CHECKS PASSED", result.stdout)

    def test_repo_release_check_passes(self):
        result = subprocess.run([sys.executable, str(RELEASE), "check"], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_repo_check_release_selftest_passes(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "check-release.py"), "--self-test"],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class PiMcpTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module(RELEASE, "release")

    def test_wrapped_entry_builds_the_same_pi_command(self):
        plain = {"mcpServers": {"storyboard-video": {"command": "docker", "args": list(BASE_ARGS)}}}
        wrapped = {"mcpServers": {"storyboard-video": {
            "command": "llm-toolbox",
            "args": ["mcp", "start", "storyboard-video", "--lazy", "--", "docker", *BASE_ARGS],
        }}}
        old = self.mod.pi_mcp(plain)
        self.assertEqual(self.mod.pi_mcp(wrapped), old)
        command = old["mcpServers"]["storyboard-video"]["args"][1]
        self.assertTrue(command.startswith("exec docker run -i --rm "), command)
        self.assertTrue(command.endswith(f"{IMAGE} mcp start storyboard-video"), command)
        self.assertNotIn("--lazy", command)

    def test_config_mounted_servers_run_as_host_user_except_whatsapp(self):
        args = ["docker", "run", "-i", "--rm", "-v", "${HOME}/c.json:/config/config.json:ro", IMAGE]
        plugin = {"mcpServers": {n: {"command": args[0], "args": args[1:]} for n in ("woodpecker", "whatsapp")}}
        out = self.mod.pi_mcp(plugin)["mcpServers"]
        self.assertIn('--user "$(id -u):$(id -g)"', out["woodpecker"]["args"][1])
        self.assertNotIn("--user", out["whatsapp"]["args"][1])


class ReleaseBumpTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module(RELEASE, "release")

    def test_version_comes_from_the_package_init(self):
        self.assertEqual(self.mod.current_version(ROOT), "3.0.3")
        self.assertEqual(self.mod.VERSION_SOURCE, "src/llm_toolbox/__init__.py")

    def test_bump_levels(self):
        self.assertEqual(self.mod.bump("0.1.7", "patch"), "0.1.8")
        self.assertEqual(self.mod.bump("0.1.7", "minor"), "0.2.0")
        self.assertEqual(self.mod.bump("0.1.7", "major"), "1.0.0")

    def test_derived_files_match_the_repo(self):
        version = self.mod.current_version(ROOT)
        files = self.mod.derived_files(ROOT, version)
        for rel, text in files.items():
            self.assertEqual(text, (ROOT / rel).read_text(), rel)
        self.assertEqual(self.mod.check(ROOT), [])

    def test_derived_files_follow_a_new_version(self):
        files = self.mod.derived_files(ROOT, "9.9.9")
        self.assertIn('"version": "9.9.9"', files[".claude-plugin/plugin.json"])
        self.assertIn('"version": "9.9.9"', files[".claude-plugin/marketplace.json"])
        self.assertIn('"version": "9.9.9"', files["package.json"])
        self.assertIn("`9.9.9`", files["README.md"])
        self.assertIn("slim-9.9.9", files[".woodpecker/build.yaml"])
        self.assertIn("whatsapp-9.9.9", files[".woodpecker/build.yaml"])
        self.assertIn("audio-9.9.9", files[".woodpecker/build.yaml"])
        self.assertIn("media-9.9.9", files[".woodpecker/build.yaml"])
        self.assertIn('requires-mcp: "llm-toolbox 9.9"', files["skills/storyboard-video/SKILL.md"])
        self.assertIn('version: "9.9.9"', files["skills/storyboard-video/SKILL.md"])

    def test_readme_version_cell_rewrites_only_image_rows(self):
        line = f"| [`{IMAGE_REPO}`](u) | `slim`, `media` | `0.0.9` |\n"
        fixed = self.mod.readme_versions(line, "1.2.3")
        self.assertIn("`1.2.3`", fixed)
        self.assertNotIn("0.0.9", fixed)
        other = "`0.0.9`\n"
        self.assertEqual(self.mod.readme_versions(other, "1.2.3"), other)

    def test_build_tags_rewrite_only_versioned_tags(self):
        text = 'tags: [slim, "slim-0.1.0", "whatsapp-0.1.0", "audio-0.1.0", "media-0.1.0"]\n'
        fixed = self.mod.build_tags(text, "2.0.0")
        self.assertEqual(
            fixed,
            'tags: [slim, "slim-2.0.0", "whatsapp-2.0.0", "audio-2.0.0", "media-2.0.0"]\n',
        )


if __name__ == "__main__":
    unittest.main()
