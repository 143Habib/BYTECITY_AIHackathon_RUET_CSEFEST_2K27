"""Risk-officer phrasings where one clause packs several plain conditions ('an elderly customer sends a transfer of at least 30000 Taka to a payee they have never paid before'): every packed condition is kept."""
import pytest

from app.compiler import compile_rule_text

CASES = [
    ('When an elderly customer sends a transfer of at least 30000 Taka to a payee they have never paid before, hold it for the analysts as a social engineering scam, and keep checking the rest.',
     {'all': [{'fact': 'event.type', 'op': 'eq', 'value': 'TRANSFER'}, {'fact': 'event.customer.segment', 'op': 'eq', 'value': 'ELDERLY'}, {'fact': 'counterparty.is_new', 'op': 'eq', 'value': True}, {'fact': 'event.amount', 'op': 'gte', 'value': 30000}]},
     ('HOLD', 'SOCIAL_ENGINEERING_SCAM', False), False),
    ('Hold it for the analysts as a dormant reactivation and keep checking the rest if the customer was last active 180 days ago or more and the amount is 500 or more percent of their average monthly outgoing amount.',
     {'all': [{'fact': 'event.customer.last_active_days', 'op': 'gte', 'value': 180}, {'fact': 'txn.amount_pct_of_monthly_avg', 'op': 'gte', 'value': 500}]},
     ('HOLD', 'DORMANT_REACTIVATION', False), False),
    ("If the same card made 4 or more card payments of 100 Taka or less in the 10 minutes before this one, decline it as card testing, freeze the account, and don't check any further rules.",
     {'fact': 'f.small_card_10m', 'op': 'gte', 'value': 4},
     ('DECLINE', 'CARD_TESTING', True), True),
    ('If the customer changed their device 30 minutes ago or less and reset their password 30 minutes ago or less, hold it for the analysts as an account takeover, and keep checking the rest.',
     {'all': [{'fact': 'f.mins_since_device_change', 'op': 'lte', 'value': 30}, {'fact': 'f.mins_since_reset', 'op': 'lte', 'value': 30}]},
     ('HOLD', 'ACCOUNT_TAKEOVER', False), False),
    ('If 3 or more different customers used this device for logins or transfers in the 60 minutes before this one, hold it for the analysts as mule activity, and keep checking the rest.',
     {'fact': 'f.dev_people_60m', 'op': 'gte', 'value': 3},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ("If this payee received transfers from 5 or more different accounts in the 30 minutes before this one, counting this one, decline it as mule activity and don't check any further rules.",
     {'fact': 'f.cp_senders_30m', 'op': 'gte', 'value': 5},
     ('DECLINE', 'MULE_ACTIVITY', False), True),
    ('If the customer logged in from 3 or more different devices in the 60 minutes before this one and the amount is at least 20000 Taka, hold it for the analysts as an account takeover, and keep checking the rest.',
     {'all': [{'fact': 'f.devices_60m', 'op': 'gte', 'value': 3}, {'fact': 'event.amount', 'op': 'gte', 'value': 20000}]},
     ('HOLD', 'ACCOUNT_TAKEOVER', False), False),
    ("If the customer's last successful login was 2 minutes ago or less and it's a transfer of at least 40000 Taka to a payee they have never paid before, hold it for the analysts as an account takeover, and keep checking the rest.",
     {'all': [{'fact': 'f.mins_since_login', 'op': 'lte', 'value': 2}, {'all': [{'fact': 'event.type', 'op': 'eq', 'value': 'TRANSFER'}, {'fact': 'event.amount', 'op': 'gte', 'value': 40000}, {'fact': 'counterparty.is_new', 'op': 'eq', 'value': True}]}]},
     ('HOLD', 'ACCOUNT_TAKEOVER', False), False),
    ('If the memo contains any of these, ignoring case: "police", "arrest", "customs", and the customer is aged 60 or more, hold it for the analysts as a social engineering scam, and keep checking the rest.',
     {'all': [{'fact': 'event.memo', 'op': 'contains_any', 'value': ['police', 'arrest', 'customs']}, {'fact': 'event.customer.age_band', 'op': 'eq', 'value': '60+'}]},
     ('HOLD', 'SOCIAL_ENGINEERING_SCAM', False), False),
    ('If the account has sent 100000 Taka or more in outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 60 minutes before this one, hold it for the analysts as mule activity, and keep checking the rest.',
     {'fact': 'f.out_sum_60m', 'op': 'gte', 'value': 100000},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ("If the payee was saved as a beneficiary 10 minutes ago or less and it's the first time this customer pays them, hold it for the analysts as a social engineering scam, and keep checking the rest.",
     {'all': [{'fact': 'counterparty.mins_since_beneficiary_add', 'op': 'lte', 'value': 10}, {'fact': 'counterparty.is_new', 'op': 'eq', 'value': True}]},
     ('HOLD', 'SOCIAL_ENGINEERING_SCAM', False), False),
    ("If the account's MFS cash-outs in the 90 minutes before this one, counting this one, went to 3 or more different agents, decline it as mule activity and keep checking the rest.",
     {'fact': 'f.agents_90m', 'op': 'gte', 'value': 3},
     ('DECLINE', 'MULE_ACTIVITY', False), False),
    ("Approve it with no fraud reason and don't check any further rules when the payment is sent by INTERNAL transfer and the amount is less than 5000 Taka.",
     {'all': [{'fact': 'event.rail', 'op': 'eq', 'value': 'INTERNAL'}, {'fact': 'event.amount', 'op': 'lt', 'value': 5000}]},
     ('APPROVE', 'NONE', False), True),
    ("If the transaction happens outside the customer's home area and their SIM was swapped 120 minutes ago or less, decline it as an account takeover, freeze the account, and don't check any further rules.",
     {'all': [{'fact': 'txn.geo_is_home', 'op': 'eq', 'value': False}, {'fact': 'f.mins_since_sim_swap', 'op': 'lte', 'value': 120}]},
     ('DECLINE', 'ACCOUNT_TAKEOVER', True), True),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_rule(text, when, then, stop):
    r = compile_rule_text(text)
    assert r["when"] == when
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop
