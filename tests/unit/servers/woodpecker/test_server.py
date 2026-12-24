from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from llm_toolbox.servers.woodpecker import server, tools as t
from llm_toolbox.servers.woodpecker.server import mcp

EXPECTED_TOOLS = {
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


class FakeClient:
    def __init__(self):
        self.calls = []

    def get(self, path, params=None):
        self.calls.append(("get", path, params))
        return {"path": path}

    def post(self, path, body=None):
        self.calls.append(("post", path, body))
        return {"path": path}


def _ctx(client):
    return SimpleNamespace(request_context=SimpleNamespace(lifespan_context=client))


def test_tools_registered():
    tools = asyncio.run(mcp.list_tools())
    names = {tool.name for tool in tools}
    assert names == EXPECTED_TOOLS, names


@pytest.mark.parametrize(("name", "kwargs", "expected"), [
    ("woodpecker_orgs", {}, ("get", "/orgs")),
    ("woodpecker_orgs", {"org_id": 3}, ("get", "/orgs/3")),
    ("woodpecker_orgs", {"full_name": "acme"}, ("get", "/orgs/lookup/acme")),
    ("woodpecker_org_permissions", {"org_id": 3}, ("get", "/orgs/3/permissions")),
    ("woodpecker_org_secrets", {"org_id": 3}, ("get", "/orgs/3/secrets")),
    ("woodpecker_org_secrets", {"org_id": 3, "name": "TOKEN"}, ("get", "/orgs/3/secrets/TOKEN")),
    ("woodpecker_org_registries", {"org_id": 3}, ("get", "/orgs/3/registries")),
    ("woodpecker_org_registries", {"org_id": 3, "name": "reg"}, ("get", "/orgs/3/registries/reg")),
    ("woodpecker_repos", {}, ("get", "/repos")),
    ("woodpecker_repos", {"repo_id": 5}, ("get", "/repos/5")),
    ("woodpecker_repos", {"full_name": "acme/app"}, ("get", "/repos/lookup/acme/app")),
    ("woodpecker_repo_branches", {"repo_id": 5}, ("get", "/repos/5/branches")),
    ("woodpecker_repo_permissions", {"repo_id": 5}, ("get", "/repos/5/permissions")),
    ("woodpecker_repo_pull_requests", {"repo_id": 5}, ("get", "/repos/5/pull_requests")),
    ("woodpecker_repo_secrets", {"repo_id": 5}, ("get", "/repos/5/secrets")),
    ("woodpecker_repo_secrets", {"repo_id": 5, "name": "n"}, ("get", "/repos/5/secrets/n")),
    ("woodpecker_repo_registries", {"repo_id": 5}, ("get", "/repos/5/registries")),
    ("woodpecker_repo_registries", {"repo_id": 5, "name": "n"}, ("get", "/repos/5/registries/n")),
    ("woodpecker_repo_cron", {"repo_id": 5}, ("get", "/repos/5/cron")),
    ("woodpecker_repo_cron", {"repo_id": 5, "cron_name": "nightly"}, ("get", "/repos/5/cron/nightly")),
    ("woodpecker_pipelines", {"repo_id": 5}, ("get", "/repos/5/pipelines")),
    ("woodpecker_pipelines", {"repo_id": 5, "pipeline_number": 12}, ("get", "/repos/5/pipelines/12")),
    ("woodpecker_pipeline_config", {"repo_id": 5, "pipeline_number": 12}, ("get", "/repos/5/pipelines/12/config")),
    ("woodpecker_pipeline_metadata", {"repo_id": 5, "pipeline_number": 12},
     ("get", "/repos/5/pipelines/12/metadata")),
    ("woodpecker_pipeline_logs", {"repo_id": 5, "pipeline_number": 12, "step_id": 4},
     ("get", "/repos/5/logs/12/4")),
    ("woodpecker_queue_pipelines", {}, ("get", "/pipelines")),
    ("woodpecker_queue_info", {}, ("get", "/queue/info")),
    ("woodpecker_secrets", {}, ("get", "/secrets")),
    ("woodpecker_secrets", {"name": "GLOBAL"}, ("get", "/secrets/GLOBAL")),
    ("woodpecker_registries", {}, ("get", "/registries")),
    ("woodpecker_registries", {"name": "reg"}, ("get", "/registries/reg")),
    ("woodpecker_agents", {}, ("get", "/agents")),
    ("woodpecker_agents", {"agent_id": 2}, ("get", "/agents/2")),
    ("woodpecker_agents", {"org_id": 3}, ("get", "/orgs/3/agents")),
    ("woodpecker_agent_tasks", {"agent_id": 2}, ("get", "/agents/2/tasks")),
    ("woodpecker_forges", {}, ("get", "/forges")),
    ("woodpecker_forges", {"forge_id": 4}, ("get", "/forges/4")),
    ("woodpecker_users", {}, ("get", "/users")),
    ("woodpecker_users", {"login": "alice"}, ("get", "/users/alice")),
    ("woodpecker_user_self", {}, ("get", "/user")),
    ("woodpecker_user_feed", {}, ("get", "/user/feed")),
    ("woodpecker_user_repos", {}, ("get", "/user/repos")),
])
def test_tool_wrappers_call_client(name, kwargs, expected):
    client = FakeClient()
    result = getattr(server, name)(_ctx(client), **kwargs)
    assert result == {"path": expected[1]}
    assert client.calls[0][:2] == expected


def test_server_info_calls_three_endpoints():
    client = FakeClient()
    result = server.woodpecker_server_info(_ctx(client))
    assert result == {
        "version": {"path": "/version"},
        "healthz": {"path": "/healthz"},
        "signature_public_key": {"path": "/signature/public-key"},
    }


def test_create_org_secret_body_and_trigger_pipeline_body():
    client = FakeClient()
    server.woodpecker_create_org_secret(
        _ctx(client), org_id=3, name="TOKEN", value="v", events=["push"], images=["img"], note="n")
    assert client.calls[0] == ("post", "/orgs/3/secrets",
                               {"name": "TOKEN", "value": "v", "events": ["push"], "images": ["img"], "note": "n"})
    client.calls.clear()
    server.woodpecker_create_org_secret(_ctx(client), org_id=3, name="TOKEN", value="v")
    assert client.calls[0][2] == {"name": "TOKEN", "value": "v"}
    client.calls.clear()
    server.woodpecker_trigger_pipeline(_ctx(client), repo_id=5, branch="main", variables={"A": "1"})
    assert client.calls[0] == ("post", "/repos/5/pipelines",
                               {"branch": "main", "variables": {"A": "1"}})
    client.calls.clear()
    server.woodpecker_trigger_pipeline(_ctx(client), repo_id=5)
    assert client.calls[0] == ("post", "/repos/5/pipelines", {})


def test_tools_module_functions_accept_fake_client():
    client = FakeClient()
    assert t.woodpecker_orgs(client, org_id=1) == {"path": "/orgs/1"}
