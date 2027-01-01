"""Income statement bounds describe inclusive instants."""

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

from codomyrmex.finance.ledger.ledger import AccountType, Ledger


def test_income_statement_accepts_aware_and_legacy_naive_dates():
    ledger = Ledger()
    cash = ledger.create_account("Assets:Cash", AccountType.ASSET)
    sales = ledger.create_account("Revenue:Sales", AccountType.REVENUE)
    txn = ledger.post_transaction(
        [
            {"account_id": cash.id, "amount": 10},
            {"account_id": sales.id, "amount": -10},
        ],
        "Sale",
    )
    assert txn.timestamp.tzinfo == UTC
    instant = datetime(2025, 1, 1, 12, tzinfo=UTC)
    local = instant.astimezone(timezone(timedelta(hours=5)))
    naive = instant.replace(tzinfo=None)
    for timestamp in (instant, local, naive):
        txn.timestamp = timestamp
        assert ledger.get_income_statement(local, naive)["total_revenue"] == Decimal(10)
        later = naive + timedelta(seconds=1)
        earlier = instant - timedelta(seconds=1)
        assert ledger.get_income_statement(start=later)["total_revenue"] == 0
        assert ledger.get_income_statement(end=earlier)["total_revenue"] == 0
