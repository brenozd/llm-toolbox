from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from actual import Actual
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.session import ServerSession
from sqlmodel import Session

from ...types import JsonObject
from . import tools as t
from .client import open_actual
from .config import load_config


@asynccontextmanager
async def lifespan(_server: FastMCP) -> AsyncIterator[Actual]:
    config = load_config()
    with open_actual(config) as actual:
        yield actual


McpContext = Context[ServerSession, Actual, object]

mcp = FastMCP("actual-budget", lifespan=lifespan)


def _actual(ctx: McpContext) -> Actual:
    actual = ctx.request_context.lifespan_context
    actual.sync()
    return actual


def _session(ctx: McpContext) -> Session:
    return _actual(ctx).session


@mcp.tool()
def list_accounts(ctx: McpContext) -> list[JsonObject]:
    """List all budget accounts with their current balance."""
    return t.list_accounts(_session(ctx))


@mcp.tool()
def list_categories(ctx: McpContext) -> list[JsonObject]:
    """List all budget categories."""
    return t.list_categories(_session(ctx))


@mcp.tool()
def list_transactions(
    ctx: McpContext,
    account: str | None = None,
    category: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> list[JsonObject]:
    """List transactions, optionally filtered by account name/id, category name/id, and date range (YYYY-MM-DD, end exclusive)."""
    return t.list_transactions(_session(ctx), account, category, start_date, end_date)


@mcp.tool()
def get_budget_amount(ctx: McpContext, month: str, category: str) -> JsonObject:
    """Get the budgeted amount for a category in a given month (month as YYYY-MM)."""
    return t.get_budget_amount(_session(ctx), month, category)


@mcp.tool()
def create_new_transaction(
    ctx: McpContext,
    account: str,
    date: str,
    amount: float,
    payee: str | None = None,
    category: str | None = None,
    notes: str | None = None,
    cleared: bool = False,  # noqa: FBT002 - mirrors the MCP tool schema default
) -> JsonObject:
    """Create a transaction (date as YYYY-MM-DD, amount positive for deposits, negative for payments)."""
    return t.create_new_transaction(_actual(ctx), account, date, amount, payee, category, notes, cleared)


@mcp.tool()
def update_existing_transaction(
    ctx: McpContext,
    transaction_id: str,
    payee: str | None = None,
    category: str | None = None,
    amount: float | None = None,
    notes: str | None = None,
    cleared: bool | None = None,
) -> JsonObject:
    """Update fields on an existing transaction by id. Only provided fields are changed."""
    return t.update_existing_transaction(_actual(ctx), transaction_id, payee, category, amount, notes, cleared)


@mcp.tool()
def set_category_budget_amount(ctx: McpContext, month: str, category: str, amount: float) -> JsonObject:
    """Set the budgeted amount for a category in a given month (month as YYYY-MM). Creates the category if missing."""
    return t.set_category_budget_amount(_actual(ctx), month, category, amount)


@mcp.tool()
def mark_transaction_transfer(ctx: McpContext, transaction_id: str, counterpart_transaction_id: str) -> JsonObject:
    """Link two existing transactions (one per account) as a transfer pair, clearing their category so they stop counting as income/spend."""
    return t.mark_transaction_transfer(_actual(ctx), transaction_id, counterpart_transaction_id)


@mcp.tool()
def create_payee_rule(
    ctx: McpContext, contains: str, category: str, run_immediately: bool = True  # noqa: FBT002 - mirrors the MCP tool schema default
) -> JsonObject:
    """Create a rule that sets `category` on any transaction whose imported bank description contains `contains`. If run_immediately, applies it to existing matching transactions too."""
    return t.create_payee_rule(_actual(ctx), contains, category, run_immediately)


@mcp.tool()
def create_transfer_rule(
    ctx: McpContext, contains: str, target_account: str, run_immediately: bool = True  # noqa: FBT002 - mirrors the MCP tool schema default
) -> JsonObject:
    """Create a rule that marks any transaction whose imported bank description contains `contains` as a transfer to/from `target_account` (name or id). If run_immediately, applies it to existing matching transactions too."""
    return t.create_transfer_rule(_actual(ctx), contains, target_account, run_immediately)


def serve() -> None:
    mcp.run()


if __name__ == "__main__":
    serve()
