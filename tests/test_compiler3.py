"""Third batch: grouping shapes, outcome placement, two-sentence rules."""
import pytest

from app.compiler import compile_rule_text

L = lambda f, o, v: {"fact": f, "op": o, "value": v}  # noqa: E731

A = L("event.amount", "gte", 50000)
NEW = L("counterparty.is_new", "eq", True)
SIM = L("f.mins_since_sim_swap", "lte", 60)

CASES = [
    ("Two things together mean we hold it for the analysts as an account takeover: the amount is 50000 Taka or more, and the payee is one this customer has never paid before. Keep checking the rest.",
     {"all": [A, NEW]}, ("HOLD", "ACCOUNT_TAKEOVER", False), False),
    ("When both the amount is 50000 Taka or more and the customer's SIM was swapped 60 minutes ago or less, decline it as an account takeover, freeze the account and don't check any further rules.",
     {"all": [A, SIM]}, ("DECLINE", "ACCOUNT_TAKEOVER", True), True),
    ("If all of the following are true: the amount is 50000 Taka or more; the payee is new to this customer; and either the customer's SIM was swapped 60 minutes ago or less or the customer failed to log in 2 or more times in the 30 minutes before this one, then decline it as an account takeover. Don't check any further rules.",
     {"all": [A, NEW, {"any": [SIM, L("f.failed_logins_30m", "gte", 2)]}]}, ("DECLINE", "ACCOUNT_TAKEOVER", False), True),
    ("Approve it with no fraud reason and don't check any further rules if the payee is one the customer first paid 365 days ago or more.",
     L("counterparty.first_seen_days", "gte", 365), ("APPROVE", "NONE", False), True),
    ("The amount is more than 100000 Taka and the transfer is sent by RTGS. In that case, hold it for the analysts as a social engineering scam and keep checking the rest.",
     {"all": [L("event.amount", "gt", 100000), L("event.rail", "eq", "RTGS")]}, ("HOLD", "SOCIAL_ENGINEERING_SCAM", False), False),
    ("If it is not the case that both the payment is made from the customer's home city and the amount is less than 10000 Taka, hold it as an account takeover and keep checking the rest.",
     {"not": {"all": [L("txn.geo_is_home", "eq", True), L("event.amount", "lt", 10000)]}}, ("HOLD", "ACCOUNT_TAKEOVER", False), False),
    ("If any one of these is true: the customer is elderly, the customer is aged 60 or more, then hold it as a social engineering scam and keep checking the rest.",
     {"any": [L("event.customer.segment", "eq", "ELDERLY"), L("event.customer.age_band", "eq", "60+")]}, ("HOLD", "SOCIAL_ENGINEERING_SCAM", False), False),
    ("If the customer's segment is one of \"STUDENT\", \"GENERAL\" and the account was last active more than 365 days ago, decline it as a dormant reactivation and keep checking the rest.",
     {"all": [L("event.customer.segment", "in", ["STUDENT", "GENERAL"]), L("event.customer.last_active_days", "gt", 365)]}, ("DECLINE", "DORMANT_REACTIVATION", False), False),
    ("If the amount is at least 20000 Taka, it is not the case that the payee is new, and the customer's balance before this payment is less than 25000 Taka, hold it as mule activity and keep checking the rest.",
     {"all": [L("event.amount", "gte", 20000), {"not": NEW}, L("account.balance", "lt", 25000)]}, ("HOLD", "MULE_ACTIVITY", False), False),
    ("Decline it as mule activity and don't check any further rules when the payee has been confirmed as a fraudster.",
     L("counterparty.confirmed_fraud", "eq", True), ("DECLINE", "MULE_ACTIVITY", False), True),
    ("If the customer's latest password reset was done by \"CALL_CENTER\" and it was 30 minutes ago or less, hold it as an account takeover and keep checking the rest.",
     None, ("HOLD", "ACCOUNT_TAKEOVER", False), False),
    ("If the amount is more than 3000 percent of the customer's average monthly outgoing amount, hold it as a dormant reactivation and keep checking the rest.",
     L("txn.amount_pct_of_monthly_avg", "gt", 3000), ("HOLD", "DORMANT_REACTIVATION", False), False),
    ("If whether the payee is new is false, approve it with no fraud reason and keep checking the rest.",
     L("counterparty.is_new", "eq", False), ("APPROVE", "NONE", False), False),
    ("If the memo contains any of these, ignoring case: \"গিফট\", \"bkash agent\", hold it as a social engineering scam and keep checking the rest.",
     L("event.memo", "contains_any", ["গিফট", "bkash agent"]), ("HOLD", "SOCIAL_ENGINEERING_SCAM", False), False),
    ("If the payee's account is one of \"X-1\", \"X-2\", or \"X-3\", decline it as mule activity, freeze the account, and don't check any further rules.",
     L("event.counterparty.account_id", "in", ["X-1", "X-2", "X-3"]), ("DECLINE", "MULE_ACTIVITY", True), True),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_compile3(text, when, then, stop):
    r = compile_rule_text(text)
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop
    if when is not None:
        assert r["when"] == when
