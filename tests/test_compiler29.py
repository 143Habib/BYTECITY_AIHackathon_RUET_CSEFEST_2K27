"""Multiples of the monthly average are percentages of it (txn.amount_pct_of_monthly_avg), never a comparison
of the average itself with a small number."""
import pytest

from app.compiler import compile_rule_text

E = ", hold it as mule activity and keep checking the rest."
P = "txn.amount_pct_of_monthly_avg"


@pytest.mark.parametrize("cond,op,value", [
    ("the amount is at least 3 times the customer's average monthly outgoing amount", "gte", 300),
    ("the amount is more than twice the customer's average monthly outgoing", "gt", 200),
    ("the amount is at least triple the customer's monthly average", "gte", 300),
    ("the amount exceeds the customer's average monthly outgoing amount", "gt", 100),
    ("the amount is 5 times or more the customer's monthly average", "gte", 500),
])
def test_multiples_of_average(cond, op, value):
    assert compile_rule_text("If " + cond + E)["when"] == {"fact": P, "op": op, "value": value}


def test_average_itself_still_read():
    assert compile_rule_text("If the customer's average monthly outgoing amount is less than 1000 Taka" + E)["when"] == \
        {"fact": "event.customer.avg_monthly_out", "op": "lt", "value": 1000}
