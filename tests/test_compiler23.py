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


@pytest.mark.parametrize("outcome,decision,reason", [
    ("don't approve it; hold it as mule activity and keep checking the rest.", "HOLD", "MULE_ACTIVITY"),
    ("do not decline it, just hold it as mule activity and keep checking the rest.", "HOLD", "MULE_ACTIVITY"),
    ("hold it, not as mule activity but as a social engineering scam, and keep checking the rest.", "HOLD",
     "SOCIAL_ENGINEERING_SCAM"),
    ("hold it rather than decline it, as mule activity, and keep checking the rest.", "HOLD", "MULE_ACTIVITY"),
    ("instead of approving it, hold it as mule activity and keep checking the rest.", "HOLD", "MULE_ACTIVITY"),
    ("hold it as mule activity (not card testing) and keep checking the rest.", "HOLD", "MULE_ACTIVITY"),
])
def test_negated_decision_and_reason_words(outcome, decision, reason):
    r = compile_rule_text(C + outcome)
    assert r["when"] == W
    assert (r["then"]["decision"], r["then"]["reason"]) == (decision, reason)


@pytest.mark.parametrize("outcome,reason", [
    ("hold it, reason MULE_ACTIVITY, and keep checking the rest.", "MULE_ACTIVITY"),
    ("hold it as SOCIAL_ENGINEERING_SCAM and keep checking the rest.", "SOCIAL_ENGINEERING_SCAM"),
    ("hold it as a dormant-account reactivation and keep checking the rest.", "DORMANT_REACTIVATION"),
    ("hold it as an account take-over and keep checking the rest.", "ACCOUNT_TAKEOVER"),
    ("approve it with reason NONE and keep checking the rest.", "NONE"),
    ("hold it as a possible card-testing attack and keep checking the rest.", "CARD_TESTING"),
])
def test_reason_spellings(outcome, reason):
    r = compile_rule_text(C + outcome)
    assert r["when"] == W and r["then"]["reason"] == reason
