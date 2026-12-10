"""Compiler paraphrase tests: desk-style texts -> exact AST (Rule Language §1.7)."""
import pytest

from app.compiler import compile_rule_text

L = lambda f, o, v: {"fact": f, "op": o, "value": v}  # noqa: E731

CASES = [
    # Night 0 (P-03)
    ("If the customer's SIM was swapped 60 minutes ago or less, and it's a transfer to a payee they have never paid before, and on top of both of those either the amount is 50000 Taka or more or the account has already sent 1 or more outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 10 minutes before this one, then decline it as an account takeover, freeze the account, and don't check any further rules.",
     {"all": [L("f.mins_since_sim_swap", "lte", 60), L("counterparty.is_new", "eq", True),
              {"any": [L("event.amount", "gte", 50000), L("f.out_count_10m", "gte", 1)]}]},
     ("DECLINE", "ACCOUNT_TAKEOVER", True), True),
    ("If the customer has failed to log in 2 or more times in the 45 minutes before this event, and their SIM was swapped 60 minutes ago or less, hold it for the analysts as an account takeover, and keep checking the rest.",
     {"all": [L("f.failed_logins_45m", "gte", 2), L("f.mins_since_sim_swap", "lte", 60)]},
     ("HOLD", "ACCOUNT_TAKEOVER", False), False),
    # card testing
    ("Hold it for the analysts as card testing when the same card has made 3 or more card payments of 100 Taka or less in the 10 minutes before this one, and keep checking the rest.",
     L("f.small_card_10m", "gte", 3), ("HOLD", "CARD_TESTING", False), False),
    ("If the largest card payment made with the same card in the 120 minutes before this one, including this one, is more than 20000 Taka, decline it as card testing and don't check any further rules.",
     L("f.card_max_120m", "gt", 20000), ("DECLINE", "CARD_TESTING", False), True),
    ("Decline it as card testing when both the payment is made online and the number of card payments with the same card in the 5 minutes before this one is at least 4. Don't check any further rules.",
     {"all": [L("event.entry_mode", "eq", "ONLINE"), L("f.card_cnt_5m", "gte", 4)]},
     ("DECLINE", "CARD_TESTING", False), True),
    # mule
    ("If 3 or more different sender accounts have made transfers to the same payee account in the 30 minutes before this one, including this one, hold it as mule activity and keep checking the rest.",
     L("f.cp_senders_30m", "gte", 3), ("HOLD", "MULE_ACTIVITY", False), False),
    ("If the payee has been confirmed as a fraudster by the bank's analysts, decline it as mule activity, freeze the account, and don't check any further rules.",
     L("counterparty.confirmed_fraud", "eq", True), ("DECLINE", "MULE_ACTIVITY", True), True),
    # social engineering
    ("If the customer is elderly and the memo contains any of these, ignoring case: \"gift\", \"lottery\", \"prize\", then hold it for the analysts as a social engineering scam and keep checking the rest.",
     {"all": [L("event.customer.segment", "eq", "ELDERLY"), L("event.memo", "contains_any", ["gift", "lottery", "prize"])]},
     ("HOLD", "SOCIAL_ENGINEERING_SCAM", False), False),
    ("Hold it as a social engineering scam when all of these are true: the customer's age band is \"60+\", the transfer is sent by RTGS, and the amount is at least 100000 Taka. Keep checking the rest.",
     {"all": [L("event.customer.age_band", "eq", "60+"), L("event.rail", "eq", "RTGS"), L("event.amount", "gte", 100000)]},
     ("HOLD", "SOCIAL_ENGINEERING_SCAM", False), False),
    # dormant
    ("If the customer was last active 180 days ago or more and the amount is more than 300 percent of their average monthly outgoing amount, decline it as a dormant reactivation and freeze the account, and don't check any further rules.",
     {"all": [L("event.customer.last_active_days", "gte", 180), L("txn.amount_pct_of_monthly_avg", "gt", 300)]},
     ("DECLINE", "DORMANT_REACTIVATION", True), True),
    # not + missing
    ("If it is not the case that the memo is missing or null, and the latest memo on an earlier transfer from the same account is something other than \"rent\", approve it with no fraud reason and keep checking the rest.",
     {"all": [{"not": L("event.memo", "is_missing", None)}, L("f.last_memo", "neq", "rent")]},
     ("APPROVE", "NONE", False), False),
    # either
    ("Either the account's available balance is less than 5000 Taka or the transaction happens when a clock in Dhaka shows an hour of 2 or less: in that case hold it for the analysts as an account takeover and keep checking the rest.",
     {"any": [L("account.balance", "lt", 5000), L("txn.hour", "lte", 2)]},
     ("HOLD", "ACCOUNT_TAKEOVER", False), False),
    # lists
    ("If the rail is one of \"NPSB\", \"BEFTN\" and the payee's bank is none of these: \"Byte City Bank\", hold it as mule activity and keep checking the rest.",
     {"all": [L("event.rail", "in", ["NPSB", "BEFTN"]), L("event.counterparty.bank", "not_in", ["Byte City Bank"])]},
     ("HOLD", "MULE_ACTIVITY", False), False),
    # types
    ("If whether the payee is new equals the number 1, decline it as an account takeover and don't check any further rules.",
     L("counterparty.is_new", "eq", 1), ("DECLINE", "ACCOUNT_TAKEOVER", False), True),
    # undefined
    ("If the customer's risk score is 80 or more, decline it as an account takeover and don't check any further rules.",
     None, ("DECLINE", "ACCOUNT_TAKEOVER", False), True),
    # sums
    ("If the total amount of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) from the same account in the 30 minutes before this one, including this one, is more than 70000 Taka, hold it as mule activity and keep checking the rest.",
     L("f.out_sum_30m_inc", "gt", 70000), ("HOLD", "MULE_ACTIVITY", False), False),
    ("If the sum of the amounts of transfers from this account to payees it has never paid before, in the 90 minutes before this one, is 40000 Taka or more, hold it for the analysts as an account takeover and keep checking the rest.",
     L("f.out_new_sum_90m", "gte", 40000), ("HOLD", "ACCOUNT_TAKEOVER", False), False),
    # device
    ("If 2 or more different customers have logged in or made transfers on the same device in the 60 minutes before this one, hold it as an account takeover and keep checking the rest.",
     L("f.dev_people_60m", "gte", 2), ("HOLD", "ACCOUNT_TAKEOVER", False), False),
    ("If the device was used for 3 or more failed logins in the 30 minutes before this one, decline it as an account takeover and don't check any further rules.",
     L("f.dev_fail_30m", "gte", 3), ("DECLINE", "ACCOUNT_TAKEOVER", False), True),
    ("If the customer changed their device 30 minutes ago or less and the password was reset 20 minutes ago or less, hold it as an account takeover and keep checking the rest.",
     {"all": [L("f.mins_since_device_change", "lte", 30), L("f.mins_since_reset", "lte", 20)]},
     ("HOLD", "ACCOUNT_TAKEOVER", False), False),
    ("If the method of the customer's latest password reset is \"CALL_CENTER\", hold it for the analysts as an account takeover and keep checking the rest.",
     L("f.last_reset_method", "eq", "CALL_CENTER"), ("HOLD", "ACCOUNT_TAKEOVER", False), False),
    # MFS
    ("If the account made 2 or more MFS cash-outs in the 10 minutes before this one, and 3 or more different agents paid MFS cash-outs from the same account in the 90 minutes before this one, including this one, decline it as mule activity and don't check any further rules.",
     {"all": [L("f.cashouts_10m", "gte", 2), L("f.agents_90m", "gte", 3)]},
     ("DECLINE", "MULE_ACTIVITY", False), True),
    # beneficiary
    ("If the customer added this payee as a beneficiary 10 minutes ago or less, hold it as a social engineering scam and keep checking the rest.",
     L("counterparty.mins_since_beneficiary_add", "lte", 10), ("HOLD", "SOCIAL_ENGINEERING_SCAM", False), False),
    # nested both/either
    ("Decline it as an account takeover when both the customer's home city is \"Rajshahi\" and either the transfer is made from a place other than the customer's home city or the account was opened 30 days ago or less. Don't check any further rules.",
     None, ("DECLINE", "ACCOUNT_TAKEOVER", False), True),
    # empty groups
    ("If the amount is one of an empty list of values, which is never true, approve it with no fraud reason and keep checking the rest.",
     L("event.amount", "in", []), ("APPROVE", "NONE", False), False),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_compile(text, when, then, stop):
    r = compile_rule_text(text)
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop
    if when is not None:
        assert r["when"] == when
