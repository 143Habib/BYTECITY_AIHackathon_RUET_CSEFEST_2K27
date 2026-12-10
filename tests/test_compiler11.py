"""Nested groups three levels deep: lists inside lists, both/either inside lists, not over groups."""
import pytest

from app.compiler import compile_rule_text

CASES = [
    ('If all of these are true: the amount is at least 10000 Taka; either the customer is a student or the customer is elderly; it is not the case that both the payee is new to this customer and the payment is sent by RTGS, hold it as mule activity and keep checking the rest.',
     {'all': [{'fact': 'event.amount', 'op': 'gte', 'value': 10000}, {'any': [{'fact': 'event.customer.segment', 'op': 'eq', 'value': 'STUDENT'}, {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'ELDERLY'}]}, {'not': {'all': [{'fact': 'counterparty.is_new', 'op': 'eq', 'value': True}, {'fact': 'event.rail', 'op': 'eq', 'value': 'RTGS'}]}}]},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the amount is at least 10000 Taka and it is not the case that the customer is a student, hold it as mule activity and keep checking the rest.',
     {'all': [{'fact': 'event.amount', 'op': 'gte', 'value': 10000}, {'not': {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'STUDENT'}}]},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If either both the amount is more than 5000 Taka and the customer is a student, or both the amount is more than 20000 Taka and the customer is salaried, hold it as mule activity and keep checking the rest.',
     {'any': [{'all': [{'fact': 'event.amount', 'op': 'gt', 'value': 5000}, {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'STUDENT'}]}, {'all': [{'fact': 'event.amount', 'op': 'gt', 'value': 20000}, {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'SALARIED'}]}]},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If it is not the case that either the customer is a student or the amount is less than 100 Taka, approve it with no fraud reason and keep checking the rest.',
     {'not': {'any': [{'fact': 'event.customer.segment', 'op': 'eq', 'value': 'STUDENT'}, {'fact': 'event.amount', 'op': 'lt', 'value': 100}]}},
     ('APPROVE', 'NONE', False), False),
    ("Decline it as an account takeover and freeze the account, and don't check any further rules, when two things come together: the customer's SIM was swapped 60 minutes ago or less, and either the payee is new to this customer or the amount is at least 50000 Taka.",
     {'all': [{'fact': 'f.mins_since_sim_swap', 'op': 'lte', 'value': 60}, {'any': [{'fact': 'counterparty.is_new', 'op': 'eq', 'value': True}, {'fact': 'event.amount', 'op': 'gte', 'value': 50000}]}]},
     ('DECLINE', 'ACCOUNT_TAKEOVER', True), True),
    ('If any one of these is true: both the amount is at least 1 Taka and the customer is elderly; the payee has been confirmed as fraud, decline it as mule activity and keep checking the rest.',
     {'any': [{'all': [{'fact': 'event.amount', 'op': 'gte', 'value': 1}, {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'ELDERLY'}]}, {'fact': 'counterparty.confirmed_fraud', 'op': 'eq', 'value': True}]},
     ('DECLINE', 'MULE_ACTIVITY', False), False),
    ('If any one of these three things is true: the customer is a student; both the amount is more than 100 Taka and the payment is sent by NPSB; it is not the case that the payee is new to this customer, hold it as mule activity and keep checking the rest.',
     {'any': [{'fact': 'event.customer.segment', 'op': 'eq', 'value': 'STUDENT'}, {'all': [{'fact': 'event.amount', 'op': 'gt', 'value': 100}, {'fact': 'event.rail', 'op': 'eq', 'value': 'NPSB'}]}, {'not': {'fact': 'counterparty.is_new', 'op': 'eq', 'value': True}}]},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If all of these hold: the amount is at least 10 Taka; any one of these: the customer is a student, the customer is elderly, hold it as mule activity and keep checking the rest.',
     {'all': [{'fact': 'event.amount', 'op': 'gte', 'value': 10}, {'any': [{'fact': 'event.customer.segment', 'op': 'eq', 'value': 'STUDENT'}, {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'ELDERLY'}]}]},
     ('HOLD', 'MULE_ACTIVITY', False), False),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_rule(text, when, then, stop):
    r = compile_rule_text(text)
    assert r["when"] == when
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop
