"""Second paraphrase batch: every remaining feature key and more sentence shapes."""
import pytest

from app.compiler import compile_rule_text

L = lambda f, o, v: {"fact": f, "op": o, "value": v}  # noqa: E731
H = ("HOLD", "MULE_ACTIVITY", False)
OUT = "outgoing payments (transfers, MFS cash-outs, card payments or bill payments)"

CASES = [
    (f"If the number of {OUT} from the same account in the 60 minutes before this one is 5 or more, hold it as mule activity and keep checking the rest.",
     L("f.out_cnt_60m", "gte", 5), H, False),
    (f"If the account sent more than 3 {OUT} in the 15 minutes before this one, hold it as mule activity and keep checking the rest.",
     L("f.out_count_15m", "gt", 3), H, False),
    (f"If the total of {OUT} from the same account in the 60 minutes before this one is more than 80000 Taka, hold it as mule activity and keep checking the rest.",
     L("f.out_sum_60m", "gt", 80000), H, False),
    (f"If fewer than 5 minutes have passed since the latest earlier outgoing payment (a transfer, MFS cash-out, card payment or bill payment) from the same account, hold it as mule activity and keep checking the rest.",
     L("f.mins_since_out", "lt", 5), H, False),
    ("If the largest transfer from the same account in the 60 minutes before this one is at least 40000 Taka, hold it as mule activity and keep checking the rest.",
     L("f.tr_max_60m", "gte", 40000), H, False),
    ("If the largest MFS cash-out from the same account in the 45 minutes before this one is 20000 Taka or more, hold it as mule activity and keep checking the rest.",
     L("f.cash_max_45m", "gte", 20000), H, False),
    ("If the customer made 3 or more MFS cash-outs in the 60 minutes before this one, hold it as mule activity and keep checking the rest.",
     L("f.cash_count_60m", "gte", 3), H, False),
    ("If the account made 2 or more bill payments in the 20 minutes before this one, hold it as mule activity and keep checking the rest.",
     L("f.bills_20m", "gte", 2), H, False),
    ("If the same card was used for 4 or more card payments in the 30 minutes before this one, hold it as mule activity and keep checking the rest.",
     L("f.card_30m", "gte", 4), H, False),
    ("If the same card was used for at least 3 card payments in the 15 minutes before this one, hold it as mule activity and keep checking the rest.",
     L("f.card_txn_15m", "gte", 3), H, False),
    ("If there were 2 or more card payments with the same card in the 10 minutes before this one, hold it as mule activity and keep checking the rest.",
     L("f.card_count_10m", "gte", 2), H, False),
    ("If the largest card payment with the same card in the 30 minutes before this one is less than 200 Taka, hold it as mule activity and keep checking the rest.",
     L("f.card_max_30m", "lt", 200), H, False),
    ("If 2 or more different sender accounts made transfers to the same payee account in the 60 minutes before this one, not counting this one, hold it as mule activity and keep checking the rest.",
     L("f.payers_60m", "gte", 2), H, False),
    ("If 3 or more different sender accounts made transfers to the same payee account in the 15 minutes before this one, including this one, hold it as mule activity and keep checking the rest.",
     L("f.senders_15m", "gte", 3), H, False),
    ("If 4 or more different sender accounts made transfers to the same payee account in the 60 minutes before this one, including this one, hold it as mule activity and keep checking the rest.",
     L("f.senders_to_cp_60m", "gte", 4), H, False),
    ("If the device was used for 2 or more transfers or MFS cash-outs of 10000 Taka or more in the 60 minutes before this one, hold it as mule activity and keep checking the rest.",
     L("f.dev_big_60m", "gte", 2), H, False),
    ("If the customer logged in from 3 or more different devices in the 60 minutes before this one, hold it as mule activity and keep checking the rest.",
     L("f.devices_60m", "gte", 3), H, False),
    ("If the customer failed to log in 3 or more times in the 25 minutes before this one, hold it as mule activity and keep checking the rest.",
     L("f.failed_25m", "gte", 3), H, False),
    ("If the sum of the amounts of the customer's transfers or logins in the 60 minutes before this one is more than 50000 Taka, hold it as mule activity and keep checking the rest.",
     L("f.cust_amt_60m", "gt", 50000), H, False),
    ("If the customer's latest successful login was 5 minutes ago or less, hold it as mule activity and keep checking the rest.",
     L("f.mins_since_login", "lte", 5), H, False),
    ("If the customer's latest failed login was less than 10 minutes ago, hold it as mule activity and keep checking the rest.",
     L("f.mins_since_fail", "lt", 10), H, False),
    ("If the new device of the customer's latest device change is \"D-77\", hold it as mule activity and keep checking the rest.",
     L("f.new_device", "eq", "D-77"), H, False),
    ("If the memo of the latest earlier transfer or MFS cash-out from the same account contains any of these, ignoring case: \"loan\", \"refund\", hold it as mule activity and keep checking the rest.",
     L("f.last_out_memo", "contains_any", ["loan", "refund"]), H, False),
    ("If the customer first paid this payee 400 days ago or more, approve it with no fraud reason and don't check any further rules.",
     L("counterparty.first_seen_days", "gte", 400), ("APPROVE", "NONE", False), True),
    # shapes
    ("Hold it for the analysts as mule activity, and keep checking the rest, when any one of these is true: the amount is more than 90000 Taka, the payee's bank is \"Shadow Bank\", or the rail is INTERNAL.",
     {"any": [L("event.amount", "gt", 90000), L("event.counterparty.bank", "eq", "Shadow Bank"), L("event.rail", "eq", "INTERNAL")]}, H, False),
    ("If it is not the case that either the customer is a student or the amount is less than 1000 Taka, hold it as mule activity and keep checking the rest.",
     {"not": {"any": [L("event.customer.segment", "eq", "STUDENT"), L("event.amount", "lt", 1000)]}}, H, False),
    ("If the merchant's category is one of \"CRYPTO\", \"GIFT_CARDS\" and the merchant's country is none of these: \"BD\", decline it as card testing and don't check any further rules.",
     {"all": [L("event.merchant.category", "in", ["CRYPTO", "GIFT_CARDS"]), L("event.merchant.country", "not_in", ["BD"])]},
     ("DECLINE", "CARD_TESTING", False), True),
    ("If the bill category is \"ELECTRICITY\" and the amount is more than 20000 Taka, hold it as mule activity and keep checking the rest.",
     {"all": [L("event.biller_category", "eq", "ELECTRICITY"), L("event.amount", "gt", 20000)]}, H, False),
    ("If the customer's account was opened less than 30 days ago and the amount is 30000 Taka or more, hold it as mule activity and keep checking the rest.",
     {"all": [L("event.customer.account_age_days", "lt", 30), L("event.amount", "gte", 30000)]}, H, False),
    ("If the payment is not made from the customer's home city, hold it as mule activity and keep checking the rest.",
     L("txn.geo_is_home", "eq", False), H, False),
    ("If the amount is the string \"7000\", hold it as mule activity and keep checking the rest.",
     L("event.amount", "eq", "7000"), H, False),
    ("If the agent is \"AG-9\" and the memo is missing or null, hold it as mule activity and keep checking the rest.",
     {"all": [L("event.agent_id", "eq", "AG-9"), L("event.memo", "is_missing", None)]}, H, False),
    ("If all of an empty list of conditions are met, which is always true, hold it as mule activity and keep checking the rest.",
     {"all": []}, H, False),
    ("If the customer's average monthly outgoing amount is 0, hold it as mule activity and keep checking the rest.",
     L("event.customer.avg_monthly_out", "eq", 0), H, False),
    ("If the hour on a clock in Dhaka is one of 1, 2, 3, hold it as mule activity and keep checking the rest.",
     L("txn.hour", "in", [1, 2, 3]), H, False),
    ("If the amount is -5 or more, hold it as mule activity and keep checking the rest.",
     L("event.amount", "gte", -5), H, False),
    ("If the customer is aged 60 or more and the transfer goes to a payee they have never paid before, hold it as a social engineering scam and keep checking the rest.",
     {"all": [L("event.customer.age_band", "eq", "60+"), L("counterparty.is_new", "eq", True)]},
     ("HOLD", "SOCIAL_ENGINEERING_SCAM", False), False),
    ("If the card is used online, decline it as card testing and don't check any further rules.",
     L("event.entry_mode", "eq", "ONLINE"), ("DECLINE", "CARD_TESTING", False), True),
    ("If the payee's name is something other than \"Rahim\", hold it as mule activity and keep checking the rest.",
     L("event.counterparty.name", "neq", "Rahim"), H, False),
    ("If the customer failed to log in 2 or more times in the 50 minutes before this one, hold it as mule activity and keep checking the rest.",
     None, H, False),
]


@pytest.mark.parametrize("text,when,then,stop", CASES)
def test_compile2(text, when, then, stop):
    r = compile_rule_text(text)
    assert (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]) == then
    assert r["stop"] == stop
    if when is not None:
        assert r["when"] == when
    else:
        assert all(x["fact"].startswith("unknown:") for x in [r["when"]] if "fact" in x)
