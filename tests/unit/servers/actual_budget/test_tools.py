from __future__ import annotations

import datetime as dt

import pytest
from actual.database import Accounts, Categories, Payees
from actual.exceptions import ActualError
from sqlmodel import Session, SQLModel, create_engine

from llm_toolbox.servers.actual_budget import serialize, tools

ACC_CHECKING = "11111111-1111-1111-1111-111111111111"
ACC_SAVINGS = "22222222-2222-2222-2222-222222222222"
ACC_NO_PAYEE = "33333333-3333-3333-3333-333333333333"
CAT_FOOD = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
CAT_INCOME = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
PAYEE_CHECKING = "cccccccc-cccc-cccc-cccc-cccccccccccc"
PAYEE_SAVINGS = "dddddddd-dddd-dddd-dddd-dddddddddddd"
PAYEE_SHOP = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"


class FakeActual:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.commits = 0

    def commit(self) -> None:
        self.commits += 1
        self.session.commit()


@pytest.fixture
def actual():
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    session = Session(engine)
    session.add_all(
        [
            Accounts(id=ACC_CHECKING, name="Checking", balance_current=120000, offbudget=False, closed=False),
            Accounts(id=ACC_SAVINGS, name="Savings", balance_current=500000, offbudget=False, closed=False),
            Accounts(id=ACC_NO_PAYEE, name="NoPayee", balance_current=0, offbudget=True, closed=True),
            Categories(id=CAT_FOOD, name="Food", cat_group="grp-1", is_income=False, hidden=False),
            Categories(id=CAT_INCOME, name="Income", cat_group="grp-1", is_income=True, hidden=True),
        ]
    )
    session.flush()
    session.add_all(
        [
            Payees(id=PAYEE_CHECKING, transfer_acct=ACC_CHECKING),
            Payees(id=PAYEE_SAVINGS, transfer_acct=ACC_SAVINGS),
            Payees(id=PAYEE_SHOP, name="Other"),
        ]
    )
    session.commit()
    fake = FakeActual(session)
    yield fake
    session.close()
    engine.dispose()


def test_list_accounts_and_categories(actual):
    assert tools.list_accounts(actual.session) == [
        {"id": ACC_CHECKING, "name": "Checking", "balance": 0.0, "offbudget": False, "closed": False},
        {"id": ACC_SAVINGS, "name": "Savings", "balance": 0.0, "offbudget": False, "closed": False},
        {"id": ACC_NO_PAYEE, "name": "NoPayee", "balance": 0.0, "offbudget": True, "closed": True},
    ]
    assert tools.list_categories(actual.session) == [
        {"id": CAT_FOOD, "name": "Food", "group_id": "grp-1", "is_income": False, "hidden": False},
        {"id": CAT_INCOME, "name": "Income", "group_id": "grp-1", "is_income": True, "hidden": True},
    ]


def test_create_and_list_transactions_with_filters(actual):
    created = tools.create_new_transaction(
        actual,
        "Checking",
        "2026-01-02",
        -10.5,
        payee="Shop",
        category="Food",
        notes="lunch",
        cleared=True,
    )
    assert created["account_name"] == "Checking"
    assert created["amount"] == -10.5
    assert created["category_name"] == "Food"
    assert created["payee"] == "Shop"
    assert created["notes"] == "lunch"
    assert created["cleared"] is True
    assert actual.commits == 1

    tools.create_new_transaction(actual, "Savings", "2026-02-03", -5)
    assert len(tools.list_transactions(actual.session)) == 2
    filtered = tools.list_transactions(
        actual.session, account="Checking", category="Food", start_date="2026-01-01", end_date="2026-02-01"
    )
    assert [t["id"] for t in filtered] == [created["id"]]


def test_update_existing_transaction(actual):
    created = tools.create_new_transaction(actual, "Checking", "2026-01-02", -10)
    updated = tools.update_existing_transaction(
        actual, created["id"], payee=PAYEE_SHOP, category="Food", amount=20, notes="x", cleared=True
    )
    assert updated["payee"] == "Other"
    assert updated["category_name"] == "Food"
    assert updated["amount"] == 20.0
    assert updated["notes"] == "x"
    assert updated["cleared"] is True

    kept = tools.update_existing_transaction(actual, created["id"])
    assert kept["notes"] == "x"
    with pytest.raises(ActualError, match="not found"):
        tools.update_existing_transaction(actual, "ffffffff-ffff-ffff-ffff-ffffffffffff")


def test_budget_amount_roundtrip(actual):
    empty = tools.get_budget_amount(actual.session, "2026-01", "Food")
    assert empty == {"month": "2026-01", "category_id": None, "category_name": "Food", "budgeted": 0.0}

    set_result = tools.set_category_budget_amount(actual, "2026-01", "Food", 250)
    assert set_result == {
        "month": "2026-01",
        "category_id": CAT_FOOD,
        "category_name": "Food",
        "budgeted": 250.0,
    }
    assert tools.get_budget_amount(actual.session, "2026-01", "Food")["budgeted"] == 250.0
    with pytest.raises(ActualError, match="not found"):
        tools.get_budget_amount(actual.session, "2026-01", "Unknown")


def test_mark_transaction_transfer(actual):
    checking = tools.create_new_transaction(actual, "Checking", "2026-01-02", -10, category="Food")
    savings = tools.create_new_transaction(actual, "Savings", "2026-01-03", 10)
    result = tools.mark_transaction_transfer(actual, checking["id"], savings["id"])
    assert result["transaction"]["id"] == checking["id"]
    assert result["counterpart"]["id"] == savings["id"]
    assert result["transaction"]["category_id"] is None
    assert result["counterpart"]["category_id"] is None
    assert result["transaction"]["account_name"] == "Checking"
    assert result["counterpart"]["account_name"] == "Savings"


def test_mark_transaction_transfer_errors(actual):
    checking = tools.create_new_transaction(actual, "Checking", "2026-01-02", -10)
    savings = tools.create_new_transaction(actual, "Savings", "2026-01-03", 10)
    with pytest.raises(ActualError, match="Transaction 'missing' not found"):
        tools.mark_transaction_transfer(actual, "missing", savings["id"])
    with pytest.raises(ActualError, match="Transaction 'missing' not found"):
        tools.mark_transaction_transfer(actual, checking["id"], "missing")

    another_checking = tools.create_new_transaction(actual, "Checking", "2026-01-04", -1)
    with pytest.raises(ActualError, match="different accounts"):
        tools.mark_transaction_transfer(actual, checking["id"], another_checking["id"])

    no_payee = tools.create_new_transaction(actual, "NoPayee", "2026-01-05", -1)
    with pytest.raises(ActualError, match="transfer payee"):
        tools.mark_transaction_transfer(actual, no_payee["id"], checking["id"])


def test_create_payee_rule(actual):
    result = tools.create_payee_rule(actual, "Shop", "Food", run_immediately=False)
    assert result["contains"] == "Shop"
    assert result["category"] == "Food"
    assert result["run_immediately"] is False
    assert result["rule_id"]


def test_create_transfer_rule(actual):
    result = tools.create_transfer_rule(actual, "Rent", "Savings", run_immediately=False)
    assert result["contains"] == "Rent"
    assert result["target_account"] == "Savings"
    assert result["run_immediately"] is False
    assert result["rule_id"]


def test_create_transfer_rule_errors(actual):
    with pytest.raises(ActualError, match="Account 'Missing' not found"):
        tools.create_transfer_rule(actual, "x", "Missing")
    with pytest.raises(ActualError, match="no transfer payee"):
        tools.create_transfer_rule(actual, "x", "NoPayee")


def test_budget_to_dict_without_budget():
    result = serialize.budget_to_dict(None, dt.date(2026, 1, 1), "Food")
    assert result == {"month": "2026-01", "category_id": None, "category_name": "Food", "budgeted": 0.0}


def test_budget_to_dict_without_category_name():
    result = serialize.budget_to_dict(None, dt.date(2026, 2, 1), None)
    assert result == {"month": "2026-02", "category_id": None, "category_name": None, "budgeted": 0.0}


def test_transaction_to_dict_without_relations():
    class Tx:
        id = "t1"
        acct = "a1"
        account = None
        payee = None
        category_id = None
        category = None
        notes = None
        cleared = 0

        def get_date(self) -> dt.date:
            return dt.date(2026, 1, 2)

        def get_amount(self) -> float:
            return 12.5

    assert serialize.transaction_to_dict(Tx()) == {
        "id": "t1",
        "account_id": "a1",
        "account_name": None,
        "date": "2026-01-02",
        "amount": 12.5,
        "payee": None,
        "category_id": None,
        "category_name": None,
        "notes": None,
        "cleared": False,
    }
