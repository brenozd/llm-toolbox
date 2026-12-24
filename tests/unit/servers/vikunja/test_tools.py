from __future__ import annotations

import asyncio
from types import SimpleNamespace

import httpx
import pytest

from llm_toolbox.servers.vikunja import server, tools as t
from llm_toolbox.servers.vikunja.server import mcp

EXPECTED_TOOLS = {
    "vikunja_projects", "vikunja_tasks", "vikunja_task", "vikunja_comments", "vikunja_labels",
    "vikunja_create_task", "vikunja_update_task", "vikunja_add_comment", "vikunja_add_label",
}


class Fake:
    """Records calls; get() returns canned task data and 404s on /tasks to exercise the fallback."""

    def __init__(self, fail_status=None):
        self.calls = []
        self.fail_status = fail_status

    def get(self, path, params=None):
        self.calls.append(("get", path, params))
        if path in ("/tasks", "/tasks/all") and self.fail_status is not None:
            raise httpx.HTTPStatusError(
                "x", request=httpx.Request("GET", "http://x"),
                response=httpx.Response(self.fail_status))
        if path == "/tasks":
            raise httpx.HTTPStatusError(
                "x", request=httpx.Request("GET", "http://x"), response=httpx.Response(404))
        return {"id": 7, "title": "old", "description": "keep", "done": False}

    def post(self, path, body=None):
        self.calls.append(("post", path, body))
        return body

    def put(self, path, body=None):
        self.calls.append(("put", path, body))
        return body


def _ctx(client):
    return SimpleNamespace(request_context=SimpleNamespace(lifespan_context=client))


def test_tools_registered():
    assert {x.name for x in asyncio.run(mcp.list_tools())} == EXPECTED_TOOLS


def test_projects_list_and_get():
    f = Fake()
    assert t.vikunja_projects(f, search="abc") == {"id": 7, "title": "old", "description": "keep", "done": False}
    assert f.calls[-1] == ("get", "/projects", {"s": "abc"})
    t.vikunja_projects(f, project_id=3)
    assert f.calls[-1] == ("get", "/projects/3", None)


def test_tasks_scopes_and_legacy_fallback():
    f = Fake()
    t.vikunja_tasks(f, per_page=9999, page=0)
    assert ("get", "/tasks", {"s": None, "filter": None, "page": 1, "per_page": 100}) in f.calls
    assert ("get", "/tasks/all", {"s": None, "filter": None, "page": 1, "per_page": 100}) in f.calls
    f2 = Fake()
    t.vikunja_tasks(f2, project_id=3, search="s", filter="done = false")
    assert f2.calls == [("get", "/projects/3/tasks",
                         {"s": "s", "filter": "done = false", "page": 1, "per_page": 50})]


def test_tasks_reraises_other_http_errors():
    f = Fake(fail_status=500)
    with pytest.raises(httpx.HTTPStatusError):
        t.vikunja_tasks(f)


def test_task_comments_labels():
    f = Fake()
    assert t.vikunja_task(f, 7)["id"] == 7
    t.vikunja_comments(f, 7)
    assert f.calls[-1][1] == "/tasks/7/comments"
    t.vikunja_labels(f, search="x")
    assert f.calls[-1] == ("get", "/labels", {"s": "x"})
    t.vikunja_add_label(f, 7, 2)
    assert f.calls[-1] == ("put", "/tasks/7/labels", {"label_id": 2})


def test_update_keeps_omitted_fields():
    f = Fake()
    out = t.vikunja_update_task(f, 7, done=True)
    assert out == {"id": 7, "title": "old", "description": "keep", "done": True}, out
    assert f.calls[-1][0] == "post"


def test_create_task_filters_none_and_rejects_empty_title():
    f = Fake()
    t.vikunja_create_task(f, 1, "New", priority=3)
    assert f.calls[-1] == ("put", "/projects/1/tasks", {"title": "New", "priority": 3})
    with pytest.raises(ValueError, match="title"):
        t.vikunja_create_task(f, 1, " ")


def test_add_comment_and_reject_empty():
    f = Fake()
    t.vikunja_add_comment(f, 7, "hello")
    assert f.calls[-1] == ("put", "/tasks/7/comments", {"comment": "hello"})
    with pytest.raises(ValueError, match="comment"):
        t.vikunja_add_comment(f, 7, " ")


@pytest.mark.parametrize(("name", "kwargs", "expected"), [
    ("vikunja_projects", {}, ("get", "/projects")),
    ("vikunja_projects", {"project_id": 3}, ("get", "/projects/3")),
    ("vikunja_tasks", {"project_id": 3}, ("get", "/projects/3/tasks")),
    ("vikunja_task", {"task_id": 7}, ("get", "/tasks/7")),
    ("vikunja_comments", {"task_id": 7}, ("get", "/tasks/7/comments")),
    ("vikunja_labels", {}, ("get", "/labels")),
    ("vikunja_create_task", {"project_id": 1, "title": "T"}, ("put", "/projects/1/tasks")),
    ("vikunja_update_task", {"task_id": 7}, ("post", "/tasks/7")),
    ("vikunja_add_comment", {"task_id": 7, "comment": "c"}, ("put", "/tasks/7/comments")),
    ("vikunja_add_label", {"task_id": 7, "label_id": 2}, ("put", "/tasks/7/labels")),
])
def test_server_tool_wrappers(name, kwargs, expected):
    f = Fake()
    result = getattr(server, name)(_ctx(f), **kwargs)
    assert result is not None
    assert any(call[:2] == expected for call in f.calls), f.calls


def test_server_tasks_without_project_falls_back():
    f = Fake()
    server.vikunja_tasks(_ctx(f))
    assert ("get", "/tasks/all", None) not in f.calls
    assert any(call[:2] == ("get", "/tasks/all") for call in f.calls)
