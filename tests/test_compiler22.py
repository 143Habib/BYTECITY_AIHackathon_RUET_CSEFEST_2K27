"""Booleans and enums said with 'not': login success, age band 60+, new payee, confirmed fraud, home area, entry mode, event kind."""
import pytest

from app.compiler import compile_rule_text

CASES = [
    ('If the login failed, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.success', 'op': 'eq', 'value': False},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the login did not fail, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.success', 'op': 'eq', 'value': True},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the login was not successful, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.success', 'op': 'eq', 'value': False},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the login succeeded, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.success', 'op': 'eq', 'value': True},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the customer is not aged 60 or more, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.age_band', 'op': 'neq', 'value': '60+'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the customer is aged 60 or more, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.age_band', 'op': 'eq', 'value': '60+'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the customer is aged under 60, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.age_band', 'op': 'neq', 'value': '60+'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the customer is aged 36-45, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.age_band', 'op': 'eq', 'value': '36-45'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the payee is not new to this customer, hold it as mule activity and keep checking the rest.',
     {'fact': 'counterparty.is_new', 'op': 'eq', 'value': False},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the customer has paid this payee before, hold it as mule activity and keep checking the rest.',
     {'fact': 'counterparty.is_new', 'op': 'eq', 'value': False},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the payee has not been confirmed as a fraudster, hold it as mule activity and keep checking the rest.',
     {'fact': 'counterparty.confirmed_fraud', 'op': 'eq', 'value': False},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ("If the transaction is not in the customer's home area, hold it as mule activity and keep checking the rest.",
     {'fact': 'txn.geo_is_home', 'op': 'eq', 'value': False},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the card payment was not made at a point of sale, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.entry_mode', 'op': 'neq', 'value': 'POS'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If it is not a transfer, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.type', 'op': 'neq', 'value': 'TRANSFER'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_rule(text, when, then, stop):
    r = compile_rule_text(text)
    assert r["when"] == when
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop
