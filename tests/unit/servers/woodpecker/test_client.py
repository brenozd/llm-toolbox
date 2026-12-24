from __future__ import annotations

import httpx
import pytest
import respx

from llm_toolbox.servers.woodpecker.client import open_woodpecker
from llm_toolbox.servers.woodpecker.config import WoodpeckerConfig


@respx.mock
def test_client_get_post_close():
    client = open_woodpecker(WoodpeckerConfig(base_url="https://wp.example", token="tok"))
    route = respx.get("https://wp.example/api/orgs").mock(
        return_value=httpx.Response(200, json=[{"id": 1}]))
    assert client.get("/orgs", {"s": None, "x": 1}) == [{"id": 1}]
    assert route.calls.last.request.url.params == httpx.QueryParams("x=1")
    assert route.calls.last.request.headers["Authorization"] == "Bearer tok"
    respx.get("https://wp.example/api/empty").mock(return_value=httpx.Response(204))
    assert client.get("/empty") is None
    respx.post("https://wp.example/api/repos/1/pipelines").mock(
        return_value=httpx.Response(200, json={"id": 9}))
    assert client.post("/repos/1/pipelines", {"branch": "main"}) == {"id": 9}
    respx.post("https://wp.example/api/empty").mock(return_value=httpx.Response(204))
    assert client.post("/empty") is None
    client.close()


@respx.mock
def test_client_raises_on_http_error():
    client = open_woodpecker(WoodpeckerConfig(base_url="https://wp.example", token="tok"))
    respx.get("https://wp.example/api/orgs").mock(return_value=httpx.Response(500))
    with pytest.raises(httpx.HTTPStatusError):
        client.get("/orgs")
    client.close()


def test_get_returns_text_for_non_json_response():
    import httpx
    from llm_toolbox.servers.woodpecker.client import WoodpeckerClient

    client = WoodpeckerClient.__new__(WoodpeckerClient)
    client._http = httpx.Client(
        base_url="http://x",
        transport=httpx.MockTransport(lambda r: httpx.Response(200, text="ok", headers={"content-type": "text/plain"})),
    )
    assert client.get("/healthz") == "ok"
