"""Each feature said the way its keyword-table Meaning reads (code names removed)."""
import pytest

from app.compiler import compile_rule_text

OUT = "transfers, MFS cash-outs, card payments or bill payments"
W = "whose time is in the {n} minutes before this event (both ends of the window included)"

MEANINGS = {
    "f.agents_90m": "the number of different agents among the earlier MFS cash-outs of the same account, " + W.format(n=90) + ", with the current event also counting",
    "f.bills_20m": "the number of earlier bill payments of the same account " + W.format(n=20),
    "f.card_30m": "the number of earlier card payments of the same card " + W.format(n=30),
    "f.card_cnt_5m": "the number of earlier card payments of the same card " + W.format(n=5),
    "f.card_count_10m": "the number of earlier card payments of the same card " + W.format(n=10),
    "f.card_max_120m": "the largest amount among the earlier card payments of the same card " + W.format(n=120) + ", including this one",
    "f.card_max_30m": "the largest amount among the earlier card payments of the same card " + W.format(n=30),
    "f.card_txn_15m": "the number of earlier card payments of the same card " + W.format(n=15),
    "f.cash_count_60m": "the number of earlier MFS cash-outs of the same customer " + W.format(n=60),
    "f.cash_max_45m": "the largest amount among the earlier MFS cash-outs of the same account " + W.format(n=45),
    "f.cashouts_10m": "the number of earlier MFS cash-outs of the same account " + W.format(n=10),
    "f.cp_senders_30m": "the number of different sender accounts among the earlier transfers to the same payee account " + W.format(n=30) + ", including this one",
    "f.cust_amt_60m": "the sum of the amounts of the earlier transfers or logins of the same customer " + W.format(n=60),
    "f.dev_big_60m": "the number of earlier transfers or MFS cash-outs of the same device whose amount is at least 10000, " + W.format(n=60),
    "f.dev_fail_30m": "the number of earlier failed logins of the same device " + W.format(n=30),
    "f.dev_people_60m": "the number of different customers among the earlier logins or transfers of the same device " + W.format(n=60),
    "f.devices_60m": "the number of different devices among the earlier logins of the same customer " + W.format(n=60),
    "f.failed_25m": "the number of earlier failed logins of the same customer " + W.format(n=25),
    "f.failed_logins_20m": "the number of earlier failed logins of the same customer " + W.format(n=20),
    "f.failed_logins_60m": "the number of earlier failed logins of the same customer " + W.format(n=60),
    "f.out_cnt_60m": f"the number of earlier outgoing payments ({OUT}) of the same account " + W.format(n=60),
    "f.out_count_20m": f"the number of earlier outgoing payments ({OUT}) of the same account " + W.format(n=20),
    "f.out_count_25m": f"the number of earlier outgoing payments ({OUT}) of the same account " + W.format(n=25),
    "f.out_new_sum_90m": "the sum of the amounts of the earlier transfers of the same account to payees the customer had never paid before, " + W.format(n=90),
    "f.out_sum_30m_inc": f"the sum of the amounts of the earlier outgoing payments ({OUT}) of the same account " + W.format(n=30) + ", with this one also counting",
    "f.out_sum_15m": f"the sum of the amounts of the earlier outgoing payments ({OUT}) of the same account " + W.format(n=15),
    "f.out_sum_90m": f"the sum of the amounts of the earlier outgoing payments ({OUT}) of the same account " + W.format(n=90),
    "f.payers_60m": "the number of different sender accounts among the earlier transfers to the same payee account " + W.format(n=60) + ", not counting this one",
    "f.senders_15m": "the number of different sender accounts among the earlier transfers to the same payee account " + W.format(n=15) + ", including this one",
    "f.senders_to_cp_60m": "the number of different sender accounts among the earlier transfers to the same payee account " + W.format(n=60) + ", including this one",
    "f.small_card_10m": "the number of earlier card payments of the same card whose amount is at most 100, " + W.format(n=10),
    "f.tr_max_60m": "the largest amount among the earlier transfers of the same account " + W.format(n=60),
    "f.mins_since_device_change": "the whole minutes since the customer's latest device change",
    "f.mins_since_fail": "the whole minutes since the customer's latest failed login",
    "f.mins_since_login": "the whole minutes since the customer's latest successful login",
    "f.mins_since_out": f"the whole minutes since the latest earlier outgoing payment ({OUT}) of the same account",
    "f.mins_since_reset": "the whole minutes since the customer's latest password reset",
    "f.mins_since_sim_swap": "the whole minutes since the customer's latest SIM swap",
}
STRING_MEANINGS = {
    "f.last_memo": "the memo of the latest earlier transfer of the same account",
    "f.last_out_memo": "the memo of the latest earlier transfer or MFS cash-out of the same account",
    "f.last_reset_method": "the method of the customer's latest earlier password reset",
    "f.new_device": "the new device of the customer's latest earlier device change",
}


@pytest.mark.parametrize("key", sorted(MEANINGS))
def test_meaning_numeric(key):
    text = f"If {MEANINGS[key]} is 3 or more, hold it as mule activity and keep checking the rest."
    r = compile_rule_text(text)
    assert r["when"] == {"fact": key, "op": "gte", "value": 3}


@pytest.mark.parametrize("key", sorted(STRING_MEANINGS))
def test_meaning_string(key):
    text = f'If {STRING_MEANINGS[key]} is "X-1", hold it as mule activity and keep checking the rest.'
    r = compile_rule_text(text)
    assert r["when"] == {"fact": key, "op": "eq", "value": "X-1"}
