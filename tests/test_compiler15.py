"""Published enums in plain words: lists with articles, negated assertions ('is not sent by RTGS', 'is not a student')."""
import pytest

from app.compiler import compile_rule_text

CASES = [
    ("If the customer's segment is one of student, elderly, hold it as mule activity and keep checking the rest.",
     {'fact': 'event.customer.segment', 'op': 'in', 'value': ['STUDENT', 'ELDERLY']},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the customer is one of these: a student, an elderly customer, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.segment', 'op': 'in', 'value': ['STUDENT', 'ELDERLY']},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the payment is sent by a rail that is none of these: NPSB, BEFTN, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.rail', 'op': 'not_in', 'value': ['NPSB', 'BEFTN']},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ("If the customer's age band is one of 18-25, 26-35, hold it as mule activity and keep checking the rest.",
     {'fact': 'event.customer.age_band', 'op': 'in', 'value': ['18-25', '26-35']},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the entry mode is ONLINE, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.entry_mode', 'op': 'eq', 'value': 'ONLINE'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the rail is INTERNAL, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.rail', 'op': 'eq', 'value': 'INTERNAL'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ("If the customer's segment is not equal to GENERAL, hold it as mule activity and keep checking the rest.",
     {'fact': 'event.customer.segment', 'op': 'neq', 'value': 'GENERAL'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the customer is a business customer, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'BUSINESS'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ("If the customer's segment is something other than salaried, hold it as mule activity and keep checking the rest.",
     {'fact': 'event.customer.segment', 'op': 'neq', 'value': 'SALARIED'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the customer is aged 46 to 59, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.age_band', 'op': 'eq', 'value': '46-59'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ("If the customer's age band is 36-45, hold it as mule activity and keep checking the rest.",
     {'fact': 'event.customer.age_band', 'op': 'eq', 'value': '36-45'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the payment is not sent by RTGS, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.rail', 'op': 'neq', 'value': 'RTGS'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the customer is not a student, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.segment', 'op': 'neq', 'value': 'STUDENT'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the customer is not elderly, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.segment', 'op': 'neq', 'value': 'ELDERLY'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the card payment was not made online, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.entry_mode', 'op': 'neq', 'value': 'ONLINE'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the customer is something other than a student, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.segment', 'op': 'neq', 'value': 'STUDENT'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_rule(text, when, then, stop):
    r = compile_rule_text(text)
    assert r["when"] == when
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop


@pytest.mark.parametrize("text", [
    'If the merchant is not in the category "JEWELRY", hold it as mule activity and keep checking the rest.',
    'If the event did not happen in "Dhaka", hold it as mule activity and keep checking the rest.',
])
def test_lost_negation_is_never_compiled_as_positive(text):
    """A 'not' the parser cannot place must fail the rule (LLM fallback / never matches), not invert it."""
    try:
        r = compile_rule_text(text)
    except Exception:
        return  # failing the rule is safe
    assert r["when"].get("op") in ("neq", "not_in") or "not" in r["when"], r
