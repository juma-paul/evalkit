"""Invoice scenarios shared by execution, comparison and storage tests."""

import pytest

from evalkit.schema import Case


@pytest.fixture
def duplicate_invoice() -> Case:
    """Paying this duplicate would send money twice, so a regression is critical."""
    return Case(
        id="inv-17",
        input={"document": "duplicate.pdf"},
        graders=["text_match"],
        expected={"text": "HOLD"},
        tags=["critical"],
    )


@pytest.fixture
def invoice_pair(duplicate_invoice: Case) -> list[Case]:
    """One duplicate and one valid invoice make a constant router 50% accurate."""
    valid_invoice = Case(
        id="inv-18",
        input={"document": "valid.pdf"},
        graders=["text_match"],
        expected={"text": "PAY"},
    )
    return [duplicate_invoice, valid_invoice]
