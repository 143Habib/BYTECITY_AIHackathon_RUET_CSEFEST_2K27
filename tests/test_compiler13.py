"""'It's a <kind> ...' leaves: the kind is kept unless the rest only exists on that kind (Night 0 R-ATO-02); compound amount phrases split."""
import pytest

from app.compiler import compile_rule_text

CASES = [
    ("If it's a card payment made online for at least 5000 Taka, hold it as card testing and keep checking the rest.",
     {'all': [{'fact': 'event.type', 'op': 'eq', 'value': 'CARD_TXN'}, {'fact': 'event.entry_mode', 'op': 'eq', 'value': 'ONLINE'}, {'fact': 'event.amount', 'op': 'gte', 'value': 5000}]},
     ('HOLD', 'CARD_TESTING', False), False),
    ("If it's an MFS cash-out of more than 20000 Taka, hold it as card testing and keep checking the rest.",
     {'all': [{'fact': 'event.type', 'op': 'eq', 'value': 'MFS_CASHOUT'}, {'fact': 'event.amount', 'op': 'gt', 'value': 20000}]},
     ('HOLD', 'CARD_TESTING', False), False),
    ('If it is not a transfer, hold it as card testing and keep checking the rest.',
     {'fact': 'event.type', 'op': 'neq', 'value': 'TRANSFER'},
     ('HOLD', 'CARD_TESTING', False), False),
    ('If the event is something other than a card payment, hold it as card testing and keep checking the rest.',
     {'fact': 'event.type', 'op': 'neq', 'value': 'CARD_TXN'},
     ('HOLD', 'CARD_TESTING', False), False),
    ("If it's a transfer of at least 10000 Taka to a payee this customer has never paid before, hold it as card testing and keep checking the rest.",
     {'all': [{'fact': 'event.type', 'op': 'eq', 'value': 'TRANSFER'}, {'fact': 'event.amount', 'op': 'gte', 'value': 10000}, {'fact': 'counterparty.is_new', 'op': 'eq', 'value': True}]},
     ('HOLD', 'CARD_TESTING', False), False),
    ("If it's a transfer to a payee this customer has never paid before of at least 10000 Taka, hold it as card testing and keep checking the rest.",
     {'all': [{'fact': 'event.type', 'op': 'eq', 'value': 'TRANSFER'}, {'fact': 'counterparty.is_new', 'op': 'eq', 'value': True}, {'fact': 'event.amount', 'op': 'gte', 'value': 10000}]},
     ('HOLD', 'CARD_TESTING', False), False),
    ("If it's a transfer to a payee this customer has never paid before, hold it as card testing and keep checking the rest.",
     {'fact': 'counterparty.is_new', 'op': 'eq', 'value': True},
     ('HOLD', 'CARD_TESTING', False), False),
    ("If it's a transfer sent by RTGS, hold it as card testing and keep checking the rest.",
     {'fact': 'event.rail', 'op': 'eq', 'value': 'RTGS'},
     ('HOLD', 'CARD_TESTING', False), False),
    ("If it's a transfer of 30000 Taka or more sent by RTGS, hold it as card testing and keep checking the rest.",
     {'all': [{'fact': 'event.type', 'op': 'eq', 'value': 'TRANSFER'}, {'fact': 'event.amount', 'op': 'gte', 'value': 30000}, {'fact': 'event.rail', 'op': 'eq', 'value': 'RTGS'}]},
     ('HOLD', 'CARD_TESTING', False), False),
    ('If it\'s a bill payment to a biller in the category "GAMING", hold it as card testing and keep checking the rest.',
     {'fact': 'event.biller_category', 'op': 'eq', 'value': 'GAMING'},
     ('HOLD', 'CARD_TESTING', False), False),
    ('If it\'s a card payment at a merchant in the category "JEWELRY", hold it as card testing and keep checking the rest.',
     {'fact': 'event.merchant.category', 'op': 'eq', 'value': 'JEWELRY'},
     ('HOLD', 'CARD_TESTING', False), False),
    ("If it's a card payment whose card made 5 or more card payments in the 10 minutes before this one, hold it as card testing and keep checking the rest.",
     {'fact': 'f.card_count_10m', 'op': 'gte', 'value': 5},
     ('HOLD', 'CARD_TESTING', False), False),
    ("If it's a transfer made at 23 o'clock or later, hold it as card testing and keep checking the rest.",
     {'all': [{'fact': 'event.type', 'op': 'eq', 'value': 'TRANSFER'}, {'fact': 'txn.hour', 'op': 'gte', 'value': 23}]},
     ('HOLD', 'CARD_TESTING', False), False),
    ("If it's a transfer made when the Dhaka hour is 23 or more, hold it as card testing and keep checking the rest.",
     {'all': [{'fact': 'event.type', 'op': 'eq', 'value': 'TRANSFER'}, {'fact': 'txn.hour', 'op': 'gte', 'value': 23}]},
     ('HOLD', 'CARD_TESTING', False), False),
    ('If it\'s a transfer whose memo is "x", hold it as card testing and keep checking the rest.',
     {'all': [{'fact': 'event.type', 'op': 'eq', 'value': 'TRANSFER'}, {'fact': 'event.memo', 'op': 'eq', 'value': 'x'}]},
     ('HOLD', 'CARD_TESTING', False), False),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_rule(text, when, then, stop):
    r = compile_rule_text(text)
    assert r["when"] == when
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop
