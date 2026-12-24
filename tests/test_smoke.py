from __future__ import annotations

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
    "vikunja_projects", "vikunja_tasks", "vikunja_task", "vikunja_comments", "vikunja_labels",
    "vikunja_create_task", "vikunja_update_task", "vikunja_add_comment", "vikunja_add_label",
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
    res = run_cli("mcp", "start", "woodpecker",
                  env={"WOODPECKER_MCP_CONFIG": "/nonexistent/config.json"}, timeout=30)
    assert res.returncode == 1
    assert "cannot start woodpecker" in res.stderr
