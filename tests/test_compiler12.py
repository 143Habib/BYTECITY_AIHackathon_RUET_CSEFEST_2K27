"""Built-in facts and plain event fields in their keyword-table wording (city or district, Dhaka hour, percent of monthly average)."""
import pytest

from app.compiler import compile_rule_text

CASES = [
    ('If the hour of the day in Dhaka when this happened is 23 or more, hold it as mule activity and keep checking the rest.',
     {'fact': 'txn.hour', 'op': 'gte', 'value': 23},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the Dhaka hour of the event is less than 6, hold it as mule activity and keep checking the rest.',
     {'fact': 'txn.hour', 'op': 'lt', 'value': 6},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ("If the amount as a percentage of the customer's average monthly outgoing amount is 200 or more, hold it as mule activity and keep checking the rest.",
     {'fact': 'txn.amount_pct_of_monthly_avg', 'op': 'gte', 'value': 200},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the number of days since the payee was first seen is less than 2, hold it as mule activity and keep checking the rest.',
     {'fact': 'counterparty.first_seen_days', 'op': 'lt', 'value': 2},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the full minutes since this customer last added this payee as a beneficiary is 5 or less, hold it as mule activity and keep checking the rest.',
     {'fact': 'counterparty.mins_since_beneficiary_add', 'op': 'lte', 'value': 5},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the available balance of the account is less than 2000 Taka, hold it as mule activity and keep checking the rest.',
     {'fact': 'account.balance', 'op': 'lt', 'value': 2000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the payee is someone this customer has never paid before, hold it as mule activity and keep checking the rest.',
     {'fact': 'counterparty.is_new', 'op': 'eq', 'value': True},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ("If the event happened in the customer's home city or district, hold it as mule activity and keep checking the rest.",
     {'fact': 'txn.geo_is_home', 'op': 'eq', 'value': True},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the customer\'s usual city or district is something other than "Dhaka", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.home_geo', 'op': 'neq', 'value': 'Dhaka'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the city or district where the event was made is "Khulna", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.geo', 'op': 'eq', 'value': 'Khulna'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ("If the event did not happen in the customer's home city or district, hold it as mule activity and keep checking the rest.",
     {'fact': 'txn.geo_is_home', 'op': 'eq', 'value': False},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the place where the event was made is "Sylhet", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.geo', 'op': 'eq', 'value': 'Sylhet'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ("If the days since the customer's account was opened is less than 30, hold it as mule activity and keep checking the rest.",
     {'fact': 'event.customer.account_age_days', 'op': 'lt', 'value': 30},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the days since the customer was last active is 60 or more, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.last_active_days', 'op': 'gte', 'value': 60},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ("If the customer's average monthly outgoing amount is less than 5000 Taka, hold it as mule activity and keep checking the rest.",
     {'fact': 'event.customer.avg_monthly_out', 'op': 'lt', 'value': 5000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the payee\'s bank is "City Bank", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.counterparty.bank', 'op': 'eq', 'value': 'City Bank'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the remittance source country is "AE", hold it as mule activity and keep checking the rest.',
     {'fact': 'event.source_country', 'op': 'eq', 'value': 'AE'},
     ('HOLD', 'MULE_ACTIVITY', False), False),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_rule(text, when, then, stop):
    r = compile_rule_text(text)
    assert r["when"] == when
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop
