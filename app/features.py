"""Feature registry and built-in facts (Rule Language §1.5, §1.6, §2).

Every feature is a pure function of (history, current event). History holds every
valid, non-duplicate event already processed in this night, in seq order, whatever
decision it got. Windows are inclusive: a past event counts when its ts lies in
[t - W*60, t]. "Minutes since" values are whole minutes, rounded down.
"""
from __future__ import annotations

from datetime import datetime

from .validation import DHAKA, MONEY_OUT

OUT4 = frozenset(MONEY_OUT)  # TRANSFER, MFS_CASHOUT, CARD_TXN, BILL_PAY
MISSING = None


def _get(ev: dict, path: str):
    cur = ev
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _typed(v):
    """Values of different JSON types differ (bool is not int)."""
    return (type(v).__name__, v)


# key extractors: (name, path)
KEYS = {
    "account": "account_id",
    "customer": "customer.id",
    "card": "card_id",
    "device": "device_id",
    "payee": "counterparty.account_id",
}


class Spec:
    """A declarative feature definition."""

    def __init__(self, name, measure, kinds, key, window=None, include_current=False,
                 filt=None, field=None):
        self.name = name
        self.measure = measure          # count | sum | max | distinct | since | latest
        self.kinds = frozenset(kinds)
        self.key = key                  # account | customer | card | device | payee
        self.window = window            # minutes or None
        self.include_current = include_current
        self.filt = filt                # None | failed | success | small_card | big | new_payee
        self.field = field              # value field for sum/max/distinct/latest


def _filter_ok(spec: Spec, ev: dict) -> bool:
    f = spec.filt
    if f is None:
        return True
    if f == "failed":
        return ev.get("success") is False
    if f == "success":
        return ev.get("success") is True
    if f == "small_card":
        a = ev.get("amount")
        return isinstance(a, int) and not isinstance(a, bool) and a <= 100
    if f == "big":
        a = ev.get("amount")
        return isinstance(a, int) and not isinstance(a, bool) and a >= 10000
    if f == "new_payee":
        cp = ev.get("counterparty")
        return isinstance(cp, dict) and cp.get("first_seen") is None
    raise ValueError(f)


def compute(spec: Spec, history: list, cur: dict):
    keypath = KEYS[spec.key]
    kval = _get(cur, keypath)
    if kval is None:
        return MISSING
    t = cur["_ts"]
    lo = t - spec.window * 60 if spec.window is not None else None
    kt = _typed(kval)

    def qualifies(ev, is_current=False):
        if ev["type"] not in spec.kinds:
            return False
        v = _get(ev, keypath)
        if v is None or _typed(v) != kt:
            return False
        if lo is not None and not (lo <= ev["_ts"] <= t):
            return False
        return _filter_ok(spec, ev)

    pool = [ev for ev in history if qualifies(ev)]
    if spec.include_current and qualifies(cur, True):
        pool.append(cur)

    m = spec.measure
    if m == "count":
        return len(pool)
    if m == "sum":
        total = 0
        for ev in pool:
            a = _get(ev, spec.field)
            if isinstance(a, int) and not isinstance(a, bool):
                total += a
        return total
    if m == "max":
        vals = [_get(ev, spec.field) for ev in pool]
        vals = [v for v in vals if isinstance(v, int) and not isinstance(v, bool)]
        return max(vals) if vals else MISSING
    if m == "distinct":
        vals = {_typed(_get(ev, spec.field)) for ev in pool if _get(ev, spec.field) is not None}
        return len(vals)
    if m == "since":
        if not pool:
            return MISSING
        last = max(ev["_ts"] for ev in pool)
        return (t - last) // 60
    if m == "latest":
        if not pool:
            return MISSING
        last = max(pool, key=lambda e: (e["_ts"], e["seq"]))
        return _get(last, spec.field)
    raise ValueError(m)


T, M, C, B, L = "TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY", "LOGIN"

SPECS: dict[str, Spec] = {}


def _add(*a, **kw):
    s = Spec(*a, **kw)
    SPECS[s.name] = s


_add("f.agents_90m", "distinct", [M], "account", 90, True, field="agent_id")
_add("f.bills_20m", "count", [B], "account", 20)
_add("f.card_30m", "count", [C], "card", 30)
_add("f.card_cnt_5m", "count", [C], "card", 5)
_add("f.card_count_10m", "count", [C], "card", 10)
_add("f.card_max_120m", "max", [C], "card", 120, True, field="amount")
_add("f.card_max_30m", "max", [C], "card", 30, field="amount")
_add("f.card_txn_15m", "count", [C], "card", 15)
_add("f.cash_count_60m", "count", [M], "customer", 60)
_add("f.cash_max_45m", "max", [M], "account", 45, field="amount")
_add("f.cashouts_10m", "count", [M], "account", 10)
_add("f.cp_senders_30m", "distinct", [T], "payee", 30, True, field="account_id")
_add("f.cust_amt_60m", "sum", [T, L], "customer", 60, field="amount")
_add("f.dev_big_60m", "count", [T, M], "device", 60, filt="big")
_add("f.dev_fail_30m", "count", [L], "device", 30, filt="failed")
_add("f.dev_people_60m", "distinct", [L, T], "device", 60, field="customer.id")
_add("f.devices_60m", "distinct", [L], "customer", 60, field="device_id")
_add("f.failed_25m", "count", [L], "customer", 25, filt="failed")
for _n in (20, 30, 45, 60):
    _add(f"f.failed_logins_{_n}m", "count", [L], "customer", _n, filt="failed")
_add("f.last_memo", "latest", [T], "account", field="memo")
_add("f.last_out_memo", "latest", [T, M], "account", field="memo")
_add("f.last_reset_method", "latest", ["PASSWORD_RESET"], "customer", field="method")
_add("f.mins_since_device_change", "since", ["DEVICE_CHANGE"], "customer")
_add("f.mins_since_fail", "since", [L], "customer", filt="failed")
_add("f.mins_since_login", "since", [L], "customer", filt="success")
_add("f.mins_since_out", "since", OUT4, "account")
_add("f.mins_since_reset", "since", ["PASSWORD_RESET"], "customer")
_add("f.mins_since_sim_swap", "since", ["SIM_SWAP"], "customer")
_add("f.new_device", "latest", ["DEVICE_CHANGE"], "customer", field="new_device_id")
_add("f.out_cnt_60m", "count", OUT4, "account", 60)
for _n in (10, 15, 20, 25, 30):
    _add(f"f.out_count_{_n}m", "count", OUT4, "account", _n)
_add("f.out_new_sum_90m", "sum", [T], "account", 90, filt="new_payee", field="amount")
_add("f.out_sum_30m_inc", "sum", OUT4, "account", 30, True, field="amount")
for _n in (15, 30, 60, 90):
    _add(f"f.out_sum_{_n}m", "sum", OUT4, "account", _n, field="amount")
_add("f.payers_60m", "distinct", [T], "payee", 60, field="account_id")
_add("f.senders_15m", "distinct", [T], "payee", 15, True, field="account_id")
_add("f.senders_to_cp_60m", "distinct", [T], "payee", 60, True, field="account_id")
_add("f.small_card_10m", "count", [C], "card", 10, filt="small_card")
_add("f.tr_max_60m", "max", [T], "account", 60, field="amount")

assert len(SPECS) == 49, len(SPECS)

BUILTINS = (
    "account.balance", "txn.hour", "txn.geo_is_home", "txn.amount_pct_of_monthly_avg",
    "counterparty.is_new", "counterparty.first_seen_days", "counterparty.confirmed_fraud",
    "counterparty.mins_since_beneficiary_add",
)

KNOWN_FACTS = set(SPECS) | set(BUILTINS)


def _dhaka(epoch: int) -> datetime:
    return datetime.fromtimestamp(epoch, DHAKA)


def builtin(name: str, cur: dict, ctx) -> object:
    """ctx provides: available(account_id), fraud_payees (set), history (list)."""
    t = cur["type"]
    out = t in OUT4
    if name == "account.balance":
        return ctx.available(cur["account_id"]) if out else MISSING
    if name == "txn.hour":
        return _dhaka(cur["_ts"]).hour if out else MISSING
    if name == "txn.geo_is_home":
        if not out or "geo" not in cur:
            return MISSING
        return cur["geo"] == cur["customer"]["home_geo"]
    if name == "txn.amount_pct_of_monthly_avg":
        if not out:
            return MISSING
        return (cur["amount"] * 100) // max(1, cur["customer"]["avg_monthly_out"])
    if t != "TRANSFER":
        return MISSING
    cp = cur["counterparty"]
    if name == "counterparty.is_new":
        return cp["first_seen"] is None
    if name == "counterparty.first_seen_days":
        if cp["first_seen"] is None:
            return MISSING
        y, m, d = (int(x) for x in cp["first_seen"].split("-"))
        from datetime import date
        return (_dhaka(cur["_ts"]).date() - date(y, m, d)).days
    if name == "counterparty.confirmed_fraud":
        return _typed(cp["account_id"]) in ctx.fraud_payees
    if name == "counterparty.mins_since_beneficiary_add":
        cust = cur["customer"]["id"]
        target = cp["account_id"]
        last = None
        for ev in ctx.history:
            if (ev["type"] == "BENEFICIARY_ADD" and ev["customer"]["id"] == cust
                    and ev["beneficiary"]["account_id"] == target):
                if last is None or ev["_ts"] >= last:
                    last = ev["_ts"]
        if last is None:
            return MISSING
        return (cur["_ts"] - last) // 60
    return MISSING


def fact_value(name: str, cur: dict, ctx):
    """Value of any fact keyword; None when missing."""
    if name.startswith("event."):
        return _get(cur, name[len("event."):]) if not name.endswith("._ts") else None
    if name in SPECS:
        return compute(SPECS[name], ctx.history, cur)
    if name in BUILTINS:
        return builtin(name, cur, ctx)
    return MISSING
