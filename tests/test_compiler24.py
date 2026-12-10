"""Whether this event counts is part of a feature's meaning: when the text says it the other way from every
feature of that window, the phrase names an undefined quantity (missing), never the nearest feature."""
import pytest

from app.compiler import compile_rule_text

E = ", hold it as mule activity and keep checking the rest."


@pytest.mark.parametrize("cond,fact", [
    ("3 or more different accounts sent transfers to this payee in the 15 minutes before this one, counting this one", "f.senders_15m"),
    ("3 or more different accounts sent transfers to this payee in the 60 minutes before this one, not counting this one", "f.payers_60m"),
    ("3 or more different accounts sent transfers to this payee in the 60 minutes before this one, including this one", "f.senders_to_cp_60m"),
    ("the account sent 5000 Taka or more in outgoing payments in the 30 minutes before this one, including this one", "f.out_sum_30m_inc"),
    ("the account sent 5000 Taka or more in outgoing payments in the 30 minutes before this one", "f.out_sum_30m"),
    ("the account made 3 or more outgoing payments in the 10 minutes before this one, not counting this one", "f.out_count_10m"),
])
def test_inclusion_picks_the_feature(cond, fact):
    assert compile_rule_text("If " + cond + E)["when"]["fact"] == fact


@pytest.mark.parametrize("cond", [
    "3 or more different accounts sent transfers to this payee in the 15 minutes before this one, not counting this one",
    "the account sent 5000 Taka or more in outgoing payments in the 15 minutes before this one, including this one",
])
def test_inclusion_mismatch_is_undefined(cond):
    assert compile_rule_text("If " + cond + E)["when"]["fact"].startswith("unknown:")
