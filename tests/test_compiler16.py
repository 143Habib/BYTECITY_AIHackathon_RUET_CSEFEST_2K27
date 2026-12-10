"""Kinds named in the introducer ('For any transfer where ...', 'Look for MFS cash-outs where ...') are part of the condition; 'the bill is'/'the salary source' are not kind lists."""
import pytest

from app.compiler import compile_rule_text

CASES = [
    ("Look for transfers where the amount is at least 90000 Taka; decline it as mule activity and freeze the account, and don't check any further rules.",
     {'all': [{'fact': 'event.type', 'op': 'eq', 'value': 'TRANSFER'}, {'fact': 'event.amount', 'op': 'gte', 'value': 90000}]},
     ('DECLINE', 'MULE_ACTIVITY', True), True),
    ("For any transfer where the amount is at least 90000 Taka, decline it as mule activity and freeze the account, and don't check any further rules.",
     {'all': [{'fact': 'event.type', 'op': 'eq', 'value': 'TRANSFER'}, {'fact': 'event.amount', 'op': 'gte', 'value': 90000}]},
     ('DECLINE', 'MULE_ACTIVITY', True), True),
    ("For any MFS cash-out whose amount is more than 30000 Taka, decline it as mule activity and freeze the account, and don't check any further rules.",
     {'all': [{'fact': 'event.type', 'op': 'eq', 'value': 'MFS_CASHOUT'}, {'fact': 'event.amount', 'op': 'gt', 'value': 30000}]},
     ('DECLINE', 'MULE_ACTIVITY', True), True),
    ("For any transfer where the payee is new to this customer, decline it as mule activity and freeze the account, and don't check any further rules.",
     {'fact': 'counterparty.is_new', 'op': 'eq', 'value': True},
     ('DECLINE', 'MULE_ACTIVITY', True), True),
    ("For any card payment or bill payment where either the amount is at least 5000 Taka or the customer is a student, decline it as mule activity and freeze the account, and don't check any further rules.",
     {'all': [{'fact': 'event.type', 'op': 'in', 'value': ['CARD_TXN', 'BILL_PAY']}, {'any': [{'fact': 'event.amount', 'op': 'gte', 'value': 5000}, {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'STUDENT'}]}]},
     ('DECLINE', 'MULE_ACTIVITY', True), True),
    ("For any payment where the amount is at least 90000 Taka, decline it as mule activity and freeze the account, and don't check any further rules.",
     {'fact': 'event.amount', 'op': 'gte', 'value': 90000},
     ('DECLINE', 'MULE_ACTIVITY', True), True),
    ('Decline it as mule activity for any transfer where the amount is at least 90000 Taka, and keep checking the rest.',
     {'all': [{'fact': 'event.type', 'op': 'eq', 'value': 'TRANSFER'}, {'fact': 'event.amount', 'op': 'gte', 'value': 90000}]},
     ('DECLINE', 'MULE_ACTIVITY', False), False),
    ("Decline it as mule activity and freeze the account, and don't check any further rules. This applies when the amount is at least 90000 Taka.",
     {'fact': 'event.amount', 'op': 'gte', 'value': 90000},
     ('DECLINE', 'MULE_ACTIVITY', True), True),
    ("The amount is at least 90000 Taka and the customer is a student. Decline it as mule activity and freeze the account, and don't check any further rules.",
     {'all': [{'fact': 'event.amount', 'op': 'gte', 'value': 90000}, {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'STUDENT'}]},
     ('DECLINE', 'MULE_ACTIVITY', True), True),
    ("Should the amount be at least 90000 Taka, decline it as mule activity and freeze the account, and don't check any further rules.",
     {'fact': 'event.amount', 'op': 'gte', 'value': 90000},
     ('DECLINE', 'MULE_ACTIVITY', True), True),
    ('If both the event is something other than a card payment and the bill is for a biller category that is one of "GAMBLING", "CRYPTO", hold it as mule activity and keep checking the rest.',
     {'all': [{'fact': 'event.type', 'op': 'neq', 'value': 'CARD_TXN'}, {'fact': 'event.biller_category', 'op': 'in', 'value': ['GAMBLING', 'CRYPTO']}]},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If either the event is something other than a card payment or the salary source is "ACME Ltd", hold it as mule activity and keep checking the rest.',
     {'any': [{'fact': 'event.type', 'op': 'neq', 'value': 'CARD_TXN'}, {'fact': 'event.source', 'op': 'eq', 'value': 'ACME Ltd'}]},
     ('HOLD', 'MULE_ACTIVITY', False), False),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_rule(text, when, then, stop):
    r = compile_rule_text(text)
    assert r["when"] == when
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop
