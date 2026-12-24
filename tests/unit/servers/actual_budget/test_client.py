from __future__ import annotations

from llm_toolbox.servers.actual_budget import client
from llm_toolbox.servers.actual_budget.config import ActualConfig


def test_open_actual_forwards_config(monkeypatch):
    captured: dict[str, object] = {}

    class FakeActual:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    monkeypatch.setattr(client, "Actual", FakeActual)
    config = ActualConfig(server_url="http://x:5006", password="pw", file="budget", cert=False)
    opened = client.open_actual(config)
    assert isinstance(opened, FakeActual)
    assert captured == {
        "base_url": "http://x:5006",
        "password": "pw",
        "file": "budget",
        "encryption_password": None,
        "data_dir": "/data",
        "cert": False,
    }
