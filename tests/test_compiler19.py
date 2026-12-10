"""Negated contains / missing / quoted values: 'does not contain any of these' is not(contains_any), 'is present' is not(is_missing), 'is not "BD"' is neq."""
import pytest

from app.compiler import compile_rule_text

CASES = [
    ('If the memo does not contain any of these, ignoring case: "gift", "prize", hold it as mule activity and keep checking the rest.',
     {'not': {'fact': 'event.memo', 'op': 'contains_any', 'value': ['gift', 'prize']}},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the memo doesn\'t contain any of these, ignoring case: "gift", "prize" and the amount is at least 500 Taka, hold it as mule activity and keep checking the rest.',
     {'all': [{'not': {'fact': 'event.memo', 'op': 'contains_any', 'value': ['gift', 'prize']}}, {'fact': 'event.amount', 'op': 'gte', 'value': 500}]},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the memo does not mention "gift" or "prize", hold it as mule activity and keep checking the rest.',
     {'not': {'fact': 'event.memo', 'op': 'contains_any', 'value': ['gift', 'prize']}},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the memo does not contain "gift", hold it as mule activity and keep checking the rest.',
     {'not': {'fact': 'event.memo', 'op': 'contains_any', 'value': ['gift']}},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the memo contains "gift", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.memo', 'op': 'contains_any', 'value': ['gift']},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the memo mentions "gift" or "prize", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.memo', 'op': 'contains_any', 'value': ['gift', 'prize']},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the memo is not missing, hold it as mule activity and keep checking the rest.',
     {'not': {'fact': 'event.memo', 'op': 'is_missing', 'value': None}},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the memo is present, hold it as mule activity and keep checking the rest.',
     {'not': {'fact': 'event.memo', 'op': 'is_missing', 'value': None}},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the memo is not missing or null, hold it as mule activity and keep checking the rest.',
     {'not': {'fact': 'event.memo', 'op': 'is_missing', 'value': None}},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the memo is missing or null, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.memo', 'op': 'is_missing', 'value': None},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the merchant country is not "BD", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.merchant.country', 'op': 'neq', 'value': 'BD'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the merchant is not in the category "GAMBLING", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.merchant.category', 'op': 'neq', 'value': 'GAMBLING'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the memo is not the string "7000", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.memo', 'op': 'neq', 'value': '7000'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_rule(text, when, then, stop):
    r = compile_rule_text(text)
    assert r["when"] == when
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop
