from __future__ import annotations

import asyncio
from types import SimpleNamespace

from llm_toolbox.servers.actual_budget import server
from llm_toolbox.servers.actual_budget.server import mcp

EXPECTED_TOOLS = {
    "list_accounts",
    "list_categories",
    "list_transactions",
    "get_budget_amount",
    "create_new_transaction",
    "update_existing_transaction",
    "set_category_budget_amount",
    "mark_transaction_transfer",
    "create_payee_rule",
    "create_transfer_rule",
}


class FakeActual:
    def __init__(self) -> None:
        self.session = object()
        self.syncs = 0

    def sync(self) -> None:
        self.syncs += 1


def _ctx(actual: FakeActual) -> SimpleNamespace:
    return SimpleNamespace(request_context=SimpleNamespace(lifespan_context=actual))


def test_tools_registered():
    tools = asyncio.run(mcp.list_tools())
    names = {tool.name for tool in tools}
    assert names == EXPECTED_TOOLS, names


def test_lifespan_opens_and_closes_actual(monkeypatch):
    actual = FakeActual()
    events: list[str] = []

    class FakeCM:
        def __enter__(self) -> FakeActual:
            events.append("enter")
            return actual

        def __exit__(self, *_exc: object) -> None:
            events.append("exit")

    monkeypatch.setattr(server, "load_config", lambda: "cfg")
    monkeypatch.setattr(server, "open_actual", lambda config: (events.append(str(config)), FakeCM())[1])

    async def run() -> None:
        async with server.lifespan(mcp) as yielded:
            assert yielded is actual

    asyncio.run(run())
    assert events == ["cfg", "enter", "exit"]


def test_serve_runs_mcp(monkeypatch):
    ran: list[bool] = []
    monkeypatch.setattr(server.mcp, "run", lambda: ran.append(True))
    server.serve()
    assert ran == [True]


def test_tool_wrappers_delegate_to_tools(monkeypatch):
    calls: list[tuple[str, tuple[object, ...]]] = []

    def record(name: str, result: object):
        def fn(*args: object) -> object:
            calls.append((name, args))
            return result

        return fn

    for name in (
        "list_accounts",
        "list_categories",
        "list_transactions",
        "get_budget_amount",
        "create_new_transaction",
        "update_existing_transaction",
        "set_category_budget_amount",
        "mark_transaction_transfer",
        "create_payee_rule",
        "create_transfer_rule",
    ):
        monkeypatch.setattr(server.t, name, record(name, {"tool": name}))

    actual = FakeActual()
    ctx = _ctx(actual)
    session = actual.session

    assert server.list_accounts(ctx) == {"tool": "list_accounts"}
    assert server.list_categories(ctx) == {"tool": "list_categories"}
    assert server.list_transactions(ctx, "Checking", "Food", "2026-01-01", "2026-02-01") == {
        "tool": "list_transactions"
    }
    assert server.get_budget_amount(ctx, "2026-01", "Food") == {"tool": "get_budget_amount"}
    assert server.create_new_transaction(ctx, "Checking", "2026-01-02", -10, "Shop", "Food", "n", True) == {
        "tool": "create_new_transaction"
    }
    assert server.update_existing_transaction(ctx, "t1", "Shop", "Food", -10, "n", True) == {
        "tool": "update_existing_transaction"
    }
    assert server.set_category_budget_amount(ctx, "2026-01", "Food", 250) == {
        "tool": "set_category_budget_amount"
    }
    assert server.mark_transaction_transfer(ctx, "t1", "t2") == {"tool": "mark_transaction_transfer"}
    assert server.create_payee_rule(ctx, "Shop", "Food", False) == {"tool": "create_payee_rule"}
    assert server.create_transfer_rule(ctx, "Rent", "Savings", False) == {"tool": "create_transfer_rule"}

    assert actual.syncs == 10
    assert calls == [
        ("list_accounts", (session,)),
        ("list_categories", (session,)),
        ("list_transactions", (session, "Checking", "Food", "2026-01-01", "2026-02-01")),
        ("get_budget_amount", (session, "2026-01", "Food")),
        ("create_new_transaction", (actual, "Checking", "2026-01-02", -10, "Shop", "Food", "n", True)),
        ("update_existing_transaction", (actual, "t1", "Shop", "Food", -10, "n", True)),
        ("set_category_budget_amount", (actual, "2026-01", "Food", 250)),
        ("mark_transaction_transfer", (actual, "t1", "t2")),
        ("create_payee_rule", (actual, "Shop", "Food", False)),
        ("create_transfer_rule", (actual, "Rent", "Savings", False)),
    ]
