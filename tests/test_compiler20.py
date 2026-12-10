"""'unless X' / 'except when X' / 'but not if X' negate X; 'neither A nor B' is not(A or B); 'but' joins like 'and'; 'not all of these'. An 'unless' clause with several conditions fails (ambiguous scope)."""
import pytest

from app.compiler import compile_rule_text

CASES = [
    ('Hold it as mule activity and keep checking the rest, unless the amount is less than 500 Taka.',
     {'not': {'fact': 'event.amount', 'op': 'lt', 'value': 500}},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('Unless the customer is a student, hold it as mule activity and keep checking the rest.',
     {'not': {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'STUDENT'}},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is at least 5000 Taka, unless the customer is a student, hold it as mule activity and keep checking the rest.',
     {'all': [{'fact': 'event.amount', 'op': 'gte', 'value': 5000}, {'not': {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'STUDENT'}}]},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is at least 5000 Taka, except when the customer is a student, hold it as mule activity and keep checking the rest.',
     {'all': [{'fact': 'event.amount', 'op': 'gte', 'value': 5000}, {'not': {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'STUDENT'}}]},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('Hold it as mule activity and keep checking the rest if the amount is at least 5000 Taka, unless the customer is a student.',
     {'all': [{'fact': 'event.amount', 'op': 'gte', 'value': 5000}, {'not': {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'STUDENT'}}]},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is at least 5000 Taka but the customer is not a student, hold it as mule activity and keep checking the rest.',
     {'all': [{'fact': 'event.amount', 'op': 'gte', 'value': 5000}, {'fact': 'event.customer.segment', 'op': 'neq', 'value': 'STUDENT'}]},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If neither the amount is at least 5000 Taka nor the customer is a student, hold it as mule activity and keep checking the rest.',
     {'not': {'any': [{'fact': 'event.amount', 'op': 'gte', 'value': 5000}, {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'STUDENT'}]}},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If not all of these are true: the amount is at least 5000 Taka; the customer is a student, hold it as mule activity and keep checking the rest.',
     {'not': {'all': [{'fact': 'event.amount', 'op': 'gte', 'value': 5000}, {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'STUDENT'}]}},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('Unless the amount is 500 Taka or more, hold it as mule activity and keep checking the rest.',
     {'not': {'fact': 'event.amount', 'op': 'gte', 'value': 500}},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is at least 5000 Taka but not if the customer is a student, hold it as mule activity and keep checking the rest.',
     {'all': [{'fact': 'event.amount', 'op': 'gte', 'value': 5000}, {'not': {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'STUDENT'}}]},
     ('HOLD', 'MULE_ACTIVITY', False), False),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_rule(text, when, then, stop):
    r = compile_rule_text(text)
    assert r["when"] == when
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop


def test_unless_with_several_conditions_fails():
    import pytest as _p
    with _p.raises(Exception):
        compile_rule_text("Unless the amount is 500 Taka or more and the customer is a student, "
                          "hold it as mule activity and keep checking the rest.")
