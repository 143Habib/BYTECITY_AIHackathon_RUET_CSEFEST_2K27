"""Optional LLM fallback for rule texts the deterministic compiler cannot fully read.

Enabled only when ANTHROPIC_API_KEY is set (and the `anthropic` package is installed).
It is called only for a rule whose deterministic parse failed or left an
unrecognised leaf. The model sees the rule text and the keyword definitions only;
its JSON is validated (keywords, operators, numbers and literals that really occur
in the text) before use. Any failure or timeout falls back to the deterministic result.

Env: NW_LLM_MODEL (default claude-opus-5-5), NW_LLM_TIMEOUT (seconds, default 4),
NW_LLM_EFFORT (default low).
"""
from __future__ import annotations

import json
import os
import re

from .features import KNOWN_FACTS

EVENT_FIELDS = {
    "event.type", "event.amount", "event.account_id", "event.customer.id", "event.customer.segment",
    "event.customer.age_band", "event.customer.account_age_days", "event.customer.last_active_days",
    "event.customer.avg_monthly_out", "event.customer.home_geo", "event.geo", "event.device_id",
    "event.rail", "event.memo", "event.counterparty.account_id", "event.counterparty.bank",
    "event.counterparty.name", "event.counterparty.first_seen", "event.agent_id", "event.card_id",
    "event.merchant.id", "event.merchant.category", "event.merchant.country", "event.entry_mode",
    "event.biller_category", "event.source", "event.source_country", "event.success",
    "event.old_device_id", "event.new_device_id", "event.method", "event.beneficiary.account_id",
    "event.beneficiary.bank", "event.beneficiary.name", "event.ref_seq", "event.verdict",
}
OPS = {"eq", "neq", "gt", "gte", "lt", "lte", "in", "not_in", "contains_any", "is_missing"}

_client = None


def enabled() -> bool:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


SYSTEM = """You translate one bank fraud rule, spoken in English, into an exact JSON condition.
Output ONLY a JSON object: {"when": <condition>}.
condition := {"fact": keyword, "op": op, "value": v} | {"all": [condition,...]} | {"any": [condition,...]} | {"not": condition}
ops: eq, neq (same JSON type), gt, gte, lt, lte (integers), in, not_in (array), contains_any (array of strings, case-insensitive substring), is_missing (value null).
Wording conventions: "X or more"/"at least X" = gte; "X or less"/"no more than X" = lte; "more than X" = gt; "less than X" = lt;
"is not equal to"/"is something other than" = neq; "it is not the case that ..." = not over the group it covers; "is missing or null" = is_missing;
"unless X"/"except when X" = not X; "neither A nor B" = not(any[A, B]); "does not contain any of these" = not(contains_any); "is present"/"is not missing" = not(is_missing);
"does not exceed X" = lte; "N minutes ago or earlier" = N or more minutes ago (gte on a minutes-since fact), "N minutes ago or later" = lte;
"is one of" = in; "is none of" = not_in; "contains any of these, ignoring case" = contains_any; "both..and"/"all of these" = all; "either..or"/"any one of these" = any.
"the number 1" means integer 1; "the string \\"7000\\"" means string "7000"; quoted text is a string literal kept exactly.
Plain-word enums: rails NPSB/BEFTN/RTGS/INTERNAL; segments STUDENT/SALARIED/BUSINESS/ELDERLY/EXPAT_FAMILY/GENERAL; age bands "18-25","26-35","36-45","46-59","60+" ("aged 60 or more" = eq "60+"); entry modes ONLINE/POS; event types TRANSFER, MFS_CASHOUT, CARD_TXN, BILL_PAY, LOGIN, ...
Event kinds: "it's an MFS cash-out of more than 20000 Taka" = all[event.type eq "MFS_CASHOUT", event.amount gt 20000]; but drop the kind when the rest only exists on that kind anyway: "it's a transfer to a payee they have never paid before" = counterparty.is_new eq true only.
A value of an earlier event (the previous transfer's memo, the device of the latest device change, the method of the latest reset) is a feature (f.last_memo, f.new_device, ...), never an event.* field.
Ignore the outcome part (approve/hold/decline, reason, freeze, stop): translate only the condition.
If a phrase names something not defined below (a risk score, a window that is not listed, ...), use the fact "unknown:<short name>".
Facts:
- event.<path>: any field of the current event: event.amount, event.rail, event.memo, event.geo, event.device_id, event.customer.segment, event.customer.age_band, event.customer.account_age_days, event.customer.last_active_days, event.customer.avg_monthly_out, event.customer.home_geo, event.counterparty.account_id/bank/name/first_seen, event.agent_id, event.card_id, event.merchant.id/category/country, event.entry_mode, event.biller_category, event.type.
- account.balance: what the customer could still spend before this event. txn.hour: Dhaka clock hour 0-23. txn.geo_is_home: geo is exactly the customer's home geo (boolean). txn.amount_pct_of_monthly_avg: floor(amount*100/max(1,avg_monthly_out)).
- counterparty.is_new: transfer to a payee never paid before (boolean). counterparty.first_seen_days: days since first paid this payee. counterparty.confirmed_fraud: analysts confirmed payee as fraudster (boolean). counterparty.mins_since_beneficiary_add: full minutes since the customer added this payee as beneficiary.
Features ("outgoing payments" = transfers, MFS cash-outs, card payments, bill payments; windows are "in the N minutes before this one"; "current counts" means including this event):
f.out_count_{10,15,20,25,30}m count outgoing same account; f.out_cnt_60m same for 60; f.out_sum_{15,30,60,90}m sum outgoing same account; f.out_sum_30m_inc sum outgoing same account 30m including current;
f.out_new_sum_90m sum of transfers to never-paid payees same account 90m; f.tr_max_60m largest transfer same account 60m; f.mins_since_out minutes since latest outgoing same account;
f.bills_20m bill payments same account; f.cashouts_10m MFS cash-outs same account; f.cash_count_60m MFS cash-outs same customer; f.cash_max_45m largest MFS cash-out same account; f.agents_90m different agents among MFS cash-outs same account incl current;
f.card_cnt_5m, f.card_count_10m, f.card_txn_15m, f.card_30m count card payments same card (5/10/15/30m); f.small_card_10m card payments of 100 or less same card 10m; f.card_max_30m largest card payment same card 30m; f.card_max_120m same 120m incl current;
f.failed_logins_{20,30,45,60}m and f.failed_25m failed logins same customer; f.dev_fail_30m failed logins same device; f.devices_60m different devices among logins same customer; f.dev_people_60m different customers among logins or transfers same device; f.dev_big_60m transfers or MFS cash-outs of 10000 or more same device;
f.cust_amt_60m sum of amounts of transfers or logins same customer; f.mins_since_login (successful login), f.mins_since_fail (failed login), f.mins_since_sim_swap, f.mins_since_reset (password reset), f.mins_since_device_change: whole minutes since latest such event of the customer;
f.new_device: new device id of latest device change; f.last_reset_method: method of latest password reset; f.last_memo: memo of latest earlier transfer same account; f.last_out_memo: memo of latest earlier transfer or MFS cash-out same account;
f.payers_60m different sender accounts among transfers to same payee 60m (current not counted); f.senders_to_cp_60m same incl current; f.senders_15m 15m incl current; f.cp_senders_30m 30m incl current."""


def _valid(cond, text: str, quotes: list, depth=0) -> bool:
    if depth > 6 or not isinstance(cond, dict):
        return False
    if "all" in cond or "any" in cond:
        kids = cond.get("all", cond.get("any"))
        return isinstance(kids, list) and all(_valid(c, text, quotes, depth + 1) for c in kids)
    if "not" in cond:
        return _valid(cond["not"], text, quotes, depth + 1)
    f, op = cond.get("fact"), cond.get("op")
    if not isinstance(f, str) or op not in OPS:
        return False
    if not (f in KNOWN_FACTS or f in EVENT_FIELDS or f.startswith("unknown:")):
        return False
    wm = re.search(r"_(\d+)m(?:_inc)?$", f)
    if wm and not re.search(r"(?<!\d)" + wm.group(1) + r"\s+minutes", text):
        return False  # a window the text never says: the rule reads an undefined feature
    vals = cond.get("value")
    for v in (vals if isinstance(vals, list) else [vals]):
        if isinstance(v, bool) or v is None:
            continue
        if isinstance(v, (int, float)):
            if not isinstance(v, int) or not re.search(r"(?<!\d)" + re.escape(str(v)) + r"(?!\d)", text):
                return False
        elif isinstance(v, str):
            if v not in quotes and not re.fullmatch(r"[A-Z_]+|\d\d-\d\d|60\+", v):
                return False
    return True


async def compile_rule(text: str):
    global _client
    import anthropic
    if _client is None:
        _client = anthropic.AsyncAnthropic(max_retries=0,
                                           timeout=float(os.environ.get("NW_LLM_TIMEOUT", "4")))
    resp = await _client.messages.create(
        model=os.environ.get("NW_LLM_MODEL", "claude-opus-5-5"),
        max_tokens=2000,
        system=SYSTEM,
        output_config={"effort": os.environ.get("NW_LLM_EFFORT", "low")},
        messages=[{"role": "user", "content": f"Rule text:\n{text}"}],
    )
    if resp.stop_reason == "refusal":
        return None
    out = "".join(b.text for b in resp.content if b.type == "text")
    m = re.search(r"\{.*\}", out, re.S)
    if not m:
        return None
    data = json.loads(m.group(0))
    when = data.get("when", data)
    quotes = re.findall(r'"([^"]*)"', text.replace("“", '"').replace("”", '"'))
    if not _valid(when, text, quotes):
        return None
    return {"when": when}
