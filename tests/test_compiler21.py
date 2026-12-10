"""Time words: 'N minutes ago or earlier' is N or more minutes ago (and 'or later' N or less); clock hours keep 'or later' = gte; account 'older/younger/newer than N days'."""
import pytest

from app.compiler import compile_rule_text

CASES = [
    ('If the account is younger than 7 days, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.account_age_days', 'op': 'lt', 'value': 7},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the account is newer than 7 days, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.account_age_days', 'op': 'lt', 'value': 7},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the account is older than 7 days, hold it as mule activity and keep checking the rest.',
     {'fact': 'event.customer.account_age_days', 'op': 'gt', 'value': 7},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the SIM swap happened 60 minutes ago or earlier, hold it as mule activity and keep checking the rest.',
     {'fact': 'f.mins_since_sim_swap', 'op': 'gte', 'value': 60},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the SIM swap happened 60 minutes ago or later, hold it as mule activity and keep checking the rest.',
     {'fact': 'f.mins_since_sim_swap', 'op': 'lte', 'value': 60},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the SIM was swapped 60 minutes ago or less, hold it as mule activity and keep checking the rest.',
     {'fact': 'f.mins_since_sim_swap', 'op': 'lte', 'value': 60},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the SIM was swapped 60 minutes ago or more, hold it as mule activity and keep checking the rest.',
     {'fact': 'f.mins_since_sim_swap', 'op': 'gte', 'value': 60},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the hour of the transaction is 23 or later, hold it as mule activity and keep checking the rest.',
     {'fact': 'txn.hour', 'op': 'gte', 'value': 23},
     ('HOLD', 'MULE_ACTIVITY', False), False),
    ('If the hour of the transaction is 5 or earlier, hold it as mule activity and keep checking the rest.',
     {'fact': 'txn.hour', 'op': 'lte', 'value': 5},
     ('HOLD', 'MULE_ACTIVITY', False), False),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_rule(text, when, then, stop):
    r = compile_rule_text(text)
    assert r["when"] == when
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop
