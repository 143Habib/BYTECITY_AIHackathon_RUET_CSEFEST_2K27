"""Outcome words said with a negation: "don't freeze the account" is no freeze; "don't stop checking" keeps
checking; a bare "and stop" stops."""
import pytest

from app.compiler import compile_rule_text

C = "If the amount is at least 5000 Taka, "
W = {"fact": "event.amount", "op": "gte", "value": 5000}

CASES = [
    ("decline it as mule activity but don't freeze the account, and keep checking the rest.", False, False),
    ("decline it as mule activity without freezing the account, and keep checking the rest.", False, False),
    ("decline it as mule activity, do not freeze the account, and keep checking the rest.", False, False),
    ("decline it as mule activity (no freeze) and keep checking the rest.", False, False),
    ("decline it as mule activity; the account should not be frozen; keep checking the rest.", False, False),
    ("decline it as mule activity and freeze the account, but keep checking the rest.", True, False),
    ("decline it as an account takeover, freeze the account, and don't check any further rules.", True, True),
    ("hold it as mule activity and don't stop checking the other rules.", False, False),
    ("hold it as mule activity and do not skip the remaining rules.", False, False),
    ("hold it as mule activity and stop checking.", False, True),
    ("hold it as mule activity and stop here.", False, True),
    ("hold it as mule activity and stop.", False, True),
]


@pytest.mark.parametrize("outcome,freeze,stop", CASES)
def test_negated_outcomes(outcome, freeze, stop):
    r = compile_rule_text(C + outcome)
    assert r["when"] == W
    assert r["then"]["freeze"] is freeze
    assert r["stop"] is stop


def test_outcome_first_bare_stop():
    r = compile_rule_text("Hold it as mule activity and stop, when the amount is at least 5000 Taka.")
    assert r["when"] == W and r["stop"] is True
