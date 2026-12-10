"""Plain event fields named by their Problem Statement 7.4-7.6 meanings."""
import pytest

from app.compiler import compile_rule_text

CASES = [
    ('If the customer\'s account at Byte City Bank is "A-7", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.account_id', 'op': 'eq', 'value': 'A-7'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the payee\'s bank is "Byte City Bank", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.counterparty.bank', 'op': 'eq', 'value': 'Byte City Bank'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the customer\'s account is one of "A-1", "A-2", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.account_id', 'op': 'in', 'value': ['A-1', 'A-2']},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the device used is "D-1", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.device_id', 'op': 'eq', 'value': 'D-1'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the card used is "K-9", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.card_id', 'op': 'eq', 'value': 'K-9'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the MFS agent who paid the cash out is "AG-1", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.agent_id', 'op': 'eq', 'value': 'AG-1'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the free text written by the customer contains any of these, ignoring case: "urgent", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.memo', 'op': 'contains_any', 'value': ['urgent']},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the kind of bill is "ELECTRICITY", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.biller_category', 'op': 'eq', 'value': 'ELECTRICITY'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the customer identifier is "C-9", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.id', 'op': 'eq', 'value': 'C-9'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the days since the account was opened is less than 10, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.account_age_days', 'op': 'lt', 'value': 10},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the payee\'s account is "X-1", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.counterparty.account_id', 'op': 'eq', 'value': 'X-1'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the payee\'s name contains any of these, ignoring case: "shop", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.counterparty.name', 'op': 'contains_any', 'value': ['shop']},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the merchant\'s country is "US", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.merchant.country', 'op': 'eq', 'value': 'US'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the merchant is "M-7", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.merchant.id', 'op': 'eq', 'value': 'M-7'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the merchant category is "GIFT_CARD", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.merchant.category', 'op': 'eq', 'value': 'GIFT_CARD'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_rule(text, when, then, stop):
    r = compile_rule_text(text)
    assert r["when"] == when
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop
