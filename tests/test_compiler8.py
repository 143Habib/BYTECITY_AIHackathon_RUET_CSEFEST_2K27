"""Numbers followed by 'Taka' in value lists, and outcome words inside quoted values."""
import pytest

from app.compiler import compile_rule_text

CASES = [
    ("If the amount is one of 500 Taka, 1000 Taka, hold it as card testing and keep checking the rest.",
     {"fact": "event.amount", "op": "in", "value": [500, 1000]}, ("HOLD", "CARD_TESTING", False), False),
    ("If the amount is 5000 Taka, hold it as card testing and keep checking the rest.",
     {"fact": "event.amount", "op": "eq", "value": 5000}, ("HOLD", "CARD_TESTING", False), False),
    ("If the amount is not equal to 5000 Taka, hold it as card testing and keep checking the rest.",
     {"fact": "event.amount", "op": "neq", "value": 5000}, ("HOLD", "CARD_TESTING", False), False),
    ("If the amount is none of these: 100, 200 Taka, hold it as card testing and keep checking the rest.",
     {"fact": "event.amount", "op": "not_in", "value": [100, 200]}, ("HOLD", "CARD_TESTING", False), False),
    ('If the memo contains any of these, ignoring case: "card testing", "hold", decline it as mule activity and keep checking the rest.',
     {"fact": "event.memo", "op": "contains_any", "value": ["card testing", "hold"]}, ("DECLINE", "MULE_ACTIVITY", False), False),
    ('If the payee name is "Approve Traders", decline it as a social engineering scam and freeze the account, and keep checking the rest.',
     {"fact": "event.counterparty.name", "op": "eq", "value": "Approve Traders"}, ("DECLINE", "SOCIAL_ENGINEERING_SCAM", True), False),
    ('If the memo is "keep checking the rest", approve it with no fraud reason and don\'t check any further rules.',
     {"fact": "event.memo", "op": "eq", "value": "keep checking the rest"}, ("APPROVE", "NONE", False), True),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_rule(text, when, then, stop):
    r = compile_rule_text(text)
    assert r["when"] == when
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop
