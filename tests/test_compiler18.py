"""Comparison wordings: negated comparatives ('does not exceed', 'is not over', 'is not below') keep their meaning, 'greater than or equal to', 'or under', 'reaches'; a 'not' the parser cannot place fails the rule."""
import pytest

from app.compiler import compile_rule_text

CASES = [
    ('If the amount is not 5000 Taka, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.amount', 'op': 'neq', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount does not exceed 5000 Taka, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.amount', 'op': 'lte', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is not over 5000 Taka, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.amount', 'op': 'lte', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is not below 5000 Taka, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.amount', 'op': 'gte', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is greater than or equal to 5000 Taka, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.amount', 'op': 'gte', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is less than or equal to 5000 Taka, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.amount', 'op': 'lte', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is 5000 Taka or under, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.amount', 'op': 'lte', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount reaches 5000 Taka, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.amount', 'op': 'gte', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount does not reach 5000 Taka, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.amount', 'op': 'lt', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is equal to or more than 5000 Taka, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.amount', 'op': 'gte', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is over 5000 Taka, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.amount', 'op': 'gt', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is below 5000 Taka, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.amount', 'op': 'lt', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the number of failed logins that were not successful in the 60 minutes before this one is 3 or more, hold it as mule activity and keep checking the rest.',
     {'fact': 'f.failed_logins_60m', 'op': 'gte', 'value': 3},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ("If the customer's logins that did not succeed in the 60 minutes before this one number 3 or more, hold it as mule activity and keep checking the rest.",
     {'fact': 'f.failed_logins_60m', 'op': 'gte', 'value': 3},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the total sent to payees the customer had never paid before in the 90 minutes before this one is more than 5000 Taka, hold it as mule activity and keep checking the rest.',
     {'fact': 'f.out_new_sum_90m', 'op': 'gt', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If it is the first time this customer pays them, hold it as mule activity and keep checking the rest.',
     {'fact': 'counterparty.is_new', 'op': 'eq', 'value': True},
     ('HOLD', 'MULE_ACTIVITY', False), False),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_rule(text, when, then, stop):
    r = compile_rule_text(text)
    assert r["when"] == when
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop
