"""Outcome wording forms: passive decisions, frozen account, every way of saying stop / keep checking."""
import pytest

from app.compiler import compile_rule_text

CASES = [
    ('If the amount is at least 5000 Taka, it should be held for the analysts as mule activity, and the rest are still checked.',
     {'fact': 'event.amount', 'op': 'gte', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is at least 5000 Taka, the payment is declined as mule activity, the account is frozen, and no further rules are checked.',
     {'fact': 'event.amount', 'op': 'gte', 'value': 5000},
     ('DECLINE', 'MULE_ACTIVITY', True), True),
    ('When the amount is at least 5000 Taka, it is approved with no fraud reason; the remaining rules are still checked.',
     {'fact': 'event.amount', 'op': 'gte', 'value': 5000},
     ('APPROVE', 'NONE', False), False),
    ('If the amount is at least 5000 Taka, decline it as card testing without checking any further rules.',
     {'fact': 'event.amount', 'op': 'gte', 'value': 5000},
     ('DECLINE', 'CARD_TESTING', False), True),
    ('If the amount is at least 5000 Taka, hold it as mule activity; after that, keep checking the rest.',
     {'fact': 'event.amount', 'op': 'gte', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is at least 5000 Taka, hold it as mule activity and then go on to check the rest.',
     {'fact': 'event.amount', 'op': 'gte', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is at least 5000 Taka, hold it as mule activity. The rest of the rules are still checked.',
     {'fact': 'event.amount', 'op': 'gte', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is at least 5000 Taka, decline it as mule activity and freeze the account. Further rules are not checked.',
     {'fact': 'event.amount', 'op': 'gte', 'value': 5000},
     ('DECLINE', 'MULE_ACTIVITY', True), True),
    ('If the amount is at least 5000 Taka, decline it as mule activity and freeze the account; do not check any further rules.',
     {'fact': 'event.amount', 'op': 'gte', 'value': 5000},
     ('DECLINE', 'MULE_ACTIVITY', True), True),
    ('If the amount is at least 5000 Taka, hold it as mule activity, and keep checking the rest of the rules.',
     {'fact': 'event.amount', 'op': 'gte', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('Where the amount is at least 5000 Taka, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.amount', 'op': 'gte', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is at least 5000 Taka, the account is frozen and the payment declined as mule activity; nothing further is checked.',
     {'fact': 'event.amount', 'op': 'gte', 'value': 5000},
     ('DECLINE', 'MULE_ACTIVITY', True), True),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_rule(text, when, then, stop):
    r = compile_rule_text(text)
    assert r["when"] == when
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop
