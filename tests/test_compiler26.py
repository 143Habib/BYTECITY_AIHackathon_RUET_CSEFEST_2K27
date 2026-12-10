"""A spoken list of values joined by 'or' ("the rail is NPSB or RTGS") is an in / not_in list; an 'or' that
starts a new condition is still a grouping."""
import pytest

from app.compiler import compile_rule_text

E = ", hold it as mule activity and keep checking the rest."


@pytest.mark.parametrize("cond,when", [
    ("the rail is NPSB or RTGS", {"fact": "event.rail", "op": "in", "value": ["NPSB", "RTGS"]}),
    ("the payment is sent by NPSB or RTGS", {"fact": "event.rail", "op": "in", "value": ["NPSB", "RTGS"]}),
    ("the rail is either NPSB or RTGS", {"fact": "event.rail", "op": "in", "value": ["NPSB", "RTGS"]}),
    ("the rail is not NPSB or RTGS", {"fact": "event.rail", "op": "not_in", "value": ["NPSB", "RTGS"]}),
    ("the customer is a student or elderly", {"fact": "event.customer.segment", "op": "in", "value": ["STUDENT", "ELDERLY"]}),
    ('the merchant category is "GAMBLING" or "CRYPTO"', {"fact": "event.merchant.category", "op": "in", "value": ["GAMBLING", "CRYPTO"]}),
    ("the amount is 100 or 200 Taka", {"fact": "event.amount", "op": "in", "value": [100, 200]}),
    ("the hour is 1, 2 or 3", {"fact": "txn.hour", "op": "in", "value": [1, 2, 3]}),
    ('the memo is "a" or "b"', {"fact": "event.memo", "op": "in", "value": ["a", "b"]}),
    ("the rail is NPSB or the customer is a student",
     {"any": [{"fact": "event.rail", "op": "eq", "value": "NPSB"}, {"fact": "event.customer.segment", "op": "eq", "value": "STUDENT"}]}),
    ("the rail is NPSB or RTGS and the amount is at least 500 Taka",
     {"all": [{"fact": "event.rail", "op": "in", "value": ["NPSB", "RTGS"]}, {"fact": "event.amount", "op": "gte", "value": 500}]}),
    ("the amount is 5000 or more", {"fact": "event.amount", "op": "gte", "value": 5000}),
])
def test_or_value_lists(cond, when):
    assert compile_rule_text("If " + cond + E)["when"] == when
