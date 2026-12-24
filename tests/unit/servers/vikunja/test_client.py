from __future__ import annotations

import httpx
import pytest
import respx

from llm_toolbox.servers.vikunja.client import open_vikunja
from llm_toolbox.servers.vikunja.config import VikunjaConfig


@respx.mock
def test_client_get_post_put_close():
    client = open_vikunja(VikunjaConfig(base_url="https://vk.example", token="tok"))
    route = respx.get("https://vk.example/api/v1/projects").mock(
        return_value=httpx.Response(200, json=[{"id": 1}]))
    assert client.get("/projects", {"s": None, "page": 1}) == [{"id": 1}]
    assert route.calls.last.request.url.params == httpx.QueryParams("page=1")
    assert route.calls.last.request.headers["Authorization"] == "Bearer tok"
    respx.get("https://vk.example/api/v1/empty").mock(return_value=httpx.Response(204))
    assert client.get("/empty") is None
    respx.post("https://vk.example/api/v1/tasks/1").mock(return_value=httpx.Response(200, json={"id": 1}))
    assert client.post("/tasks/1", {"title": "t"}) == {"id": 1}
    respx.post("https://vk.example/api/v1/empty").mock(return_value=httpx.Response(204))
    assert client.post("/empty") is None
    respx.put("https://vk.example/api/v1/labels").mock(return_value=httpx.Response(200, json={"ok": True}))
    assert client.put("/labels", {"label_id": 1}) == {"ok": True}
    respx.put("https://vk.example/api/v1/empty").mock(return_value=httpx.Response(204))
    assert client.put("/empty") is None
    client.close()


@respx.mock
def test_client_raises_on_http_error():
    client = open_vikunja(VikunjaConfig(base_url="https://vk.example", token="tok"))
    respx.get("https://vk.example/api/v1/projects").mock(return_value=httpx.Response(401))
    with pytest.raises(httpx.HTTPStatusError):
        client.get("/projects")
    client.close()
