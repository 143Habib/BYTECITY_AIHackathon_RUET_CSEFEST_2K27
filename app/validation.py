"""Request validation and typed projection (Problem Statement §7, §8.4).

validate_shape() checks everything that does not need session state and returns
a projected event that holds only the fields the contract defines for its type.
Unknown extra fields are dropped so they can never influence a decision or a
feature (Problem Statement §7.2: "Ignore them").
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

DHAKA = timezone(timedelta(hours=6))

MONEY_OUT = ("TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY")
MONEY_IN = ("SALARY_CREDIT", "REMITTANCE_IN")
MONEY = MONEY_OUT + MONEY_IN

EVENT_TYPES = {
    "ANALYST_VERDICT", "BENEFICIARY_ADD", "BILL_PAY", "CARD_TXN", "DEVICE_CHANGE",
    "LOGIN", "MFS_CASHOUT", "PASSWORD_RESET", "REMITTANCE_IN", "RULES_UPDATE",
    "SALARY_CREDIT", "SESSION_END", "SESSION_START", "SIM_SWAP", "TRANSFER",
}

SEGMENTS = {"STUDENT", "SALARIED", "BUSINESS", "ELDERLY", "EXPAT_FAMILY", "GENERAL"}
AGE_BANDS = {"18-25", "26-35", "36-45", "46-59", "60+"}
RAILS = {"NPSB", "BEFTN", "RTGS", "INTERNAL"}
ENTRY_MODES = {"ONLINE", "POS"}
VERDICTS = {"FRAUD", "LEGIT"}
DECISIONS = {"APPROVE", "HOLD", "DECLINE"}
REASONS = {"ACCOUNT_TAKEOVER", "MULE_ACTIVITY", "SOCIAL_ENGINEERING_SCAM", "CARD_TESTING",
           "DORMANT_REACTIVATION", "NONE"}

TS_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})\+06:00$")
DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


class Invalid(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def parse_ts(value) -> int:
    """Parse a contract timestamp to epoch seconds, or raise INVALID_FIELD."""
    if not isinstance(value, str):
        raise Invalid("INVALID_FIELD")
    m = TS_RE.match(value)
    if not m:
        raise Invalid("INVALID_FIELD")
    try:
        dt = datetime(*(int(g) for g in m.groups()), tzinfo=DHAKA)
    except ValueError:
        raise Invalid("INVALID_FIELD")
    return int(dt.timestamp())


def parse_date(value) -> date:
    if not isinstance(value, str):
        raise Invalid("INVALID_FIELD")
    m = DATE_RE.match(value)
    if not m:
        raise Invalid("INVALID_FIELD")
    try:
        return date(*(int(g) for g in m.groups()))
    except ValueError:
        raise Invalid("INVALID_FIELD")


def is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


# ---------------------------------------------------------------- field helpers

def _req(obj: dict, key: str):
    if key not in obj or obj[key] is None:
        raise Invalid("MISSING_FIELD")
    return obj[key]


def _str(obj: dict, key: str) -> str:
    v = _req(obj, key)
    if not isinstance(v, str):
        raise Invalid("INVALID_FIELD")
    return v


def _int(obj: dict, key: str, minimum: int | None = None) -> int:
    v = _req(obj, key)
    if not is_int(v):
        raise Invalid("INVALID_FIELD")
    if minimum is not None and v < minimum:
        raise Invalid("INVALID_FIELD")
    return v


def _bool(obj: dict, key: str) -> bool:
    v = _req(obj, key)
    if not isinstance(v, bool):
        raise Invalid("INVALID_FIELD")
    return v


def _enum(obj: dict, key: str, allowed: set) -> str:
    v = _req(obj, key)
    if not isinstance(v, str) or v not in allowed:
        raise Invalid("INVALID_FIELD")
    return v


def _obj(obj: dict, key: str) -> dict:
    v = _req(obj, key)
    if not isinstance(v, dict):
        raise Invalid("INVALID_FIELD")
    return v


def _customer(ev: dict) -> dict:
    c = _obj(ev, "customer")
    return {
        "id": _str(c, "id"),
        "segment": _enum(c, "segment", SEGMENTS),
        "age_band": _enum(c, "age_band", AGE_BANDS),
        "account_age_days": _int(c, "account_age_days", 0),
        "last_active_days": _int(c, "last_active_days", 0),
        "avg_monthly_out": _int(c, "avg_monthly_out", 0),
        "home_geo": _str(c, "home_geo"),
    }


def _memo(ev: dict, out: dict) -> None:
    if "memo" in ev and ev["memo"] is not None:
        if not isinstance(ev["memo"], str):
            raise Invalid("INVALID_FIELD")
        out["memo"] = ev["memo"]


def _ruleset(v) -> dict:
    """Light structural check. The grader's rulesets are well-formed (Rule Language §1.1)."""
    if v is None:
        raise Invalid("MISSING_FIELD")
    if not isinstance(v, dict):
        raise Invalid("INVALID_FIELD")
    rules = _req(v, "rules")
    if not isinstance(rules, list):
        raise Invalid("INVALID_FIELD")
    default = _obj(v, "default")
    out_rules = []
    for r in rules:
        if not isinstance(r, dict):
            raise Invalid("INVALID_FIELD")
        out_rules.append({
            "id": _str(r, "id"),
            "priority": _int(r, "priority"),
            "enabled": _bool(r, "enabled"),
            "text": _str(r, "text"),
        })
    return {
        "version": v.get("version") if isinstance(v.get("version"), str) else "",
        "default": {
            "decision": _enum(default, "decision", DECISIONS),
            "reason": _enum(default, "reason", REASONS),
        },
        "rules": out_rules,
    }


def _config(ev: dict) -> dict:
    c = _obj(ev, "config")
    out = {
        "night_start": parse_ts(_req(c, "night_start")),
        "night_end": parse_ts(_req(c, "night_end")),
        "hold_capacity_per_hour": _int(c, "hold_capacity_per_hour", 0),
        "gap_timeout_ms": _int(c, "gap_timeout_ms", 0),
    }
    accs = _req(c, "accounts")
    if not isinstance(accs, list):
        raise Invalid("INVALID_FIELD")
    accounts = []
    for a in accs:
        if not isinstance(a, dict):
            raise Invalid("INVALID_FIELD")
        accounts.append({
            "account_id": _str(a, "account_id"),
            "customer_id": _str(a, "customer_id"),
            "balance": _int(a, "balance", 0),
        })
    out["accounts"] = accounts
    out["rules"] = _ruleset(c.get("rules"))
    return out


# ---------------------------------------------------------------- per type

def _fields(t: str, ev: dict, out: dict) -> None:
    if t == "SESSION_START":
        out["config"] = _config(ev)
    elif t == "RULES_UPDATE":
        out["rules"] = _ruleset(ev.get("rules"))
    elif t == "SESSION_END":
        pass
    elif t == "ANALYST_VERDICT":
        out["ref_seq"] = _int(ev, "ref_seq", 1)
        out["verdict"] = _enum(ev, "verdict", VERDICTS)
    elif t == "SIM_SWAP":
        out["customer"] = _customer(ev)
    elif t == "LOGIN":
        out["customer"] = _customer(ev)
        out["device_id"] = _str(ev, "device_id")
        out["geo"] = _str(ev, "geo")
        out["success"] = _bool(ev, "success")
    elif t == "DEVICE_CHANGE":
        out["customer"] = _customer(ev)
        out["old_device_id"] = _str(ev, "old_device_id")
        out["new_device_id"] = _str(ev, "new_device_id")
    elif t == "PASSWORD_RESET":
        out["customer"] = _customer(ev)
        out["device_id"] = _str(ev, "device_id")
        out["method"] = _str(ev, "method")
    elif t == "BENEFICIARY_ADD":
        out["customer"] = _customer(ev)
        b = _obj(ev, "beneficiary")
        out["beneficiary"] = {"account_id": _str(b, "account_id"), "bank": _str(b, "bank"),
                              "name": _str(b, "name")}
    else:  # money events
        out["customer"] = _customer(ev)
        out["account_id"] = _str(ev, "account_id")
        out["amount"] = _int(ev, "amount", 1)
        if t == "TRANSFER":
            out["rail"] = _enum(ev, "rail", RAILS)
            out["device_id"] = _str(ev, "device_id")
            out["geo"] = _str(ev, "geo")
            cp = _obj(ev, "counterparty")
            cpo = {"account_id": _str(cp, "account_id"), "bank": _str(cp, "bank"),
                   "name": _str(cp, "name")}
            if "first_seen" not in cp:
                raise Invalid("MISSING_FIELD")
            fs = cp["first_seen"]
            if fs is not None:
                parse_date(fs)
            cpo["first_seen"] = fs
            out["counterparty"] = cpo
            _memo(ev, out)
        elif t == "MFS_CASHOUT":
            out["agent_id"] = _str(ev, "agent_id")
            out["geo"] = _str(ev, "geo")
            _memo(ev, out)
        elif t == "CARD_TXN":
            out["card_id"] = _str(ev, "card_id")
            m = _obj(ev, "merchant")
            out["merchant"] = {"id": _str(m, "id"), "category": _str(m, "category"),
                               "country": _str(m, "country")}
            out["entry_mode"] = _enum(ev, "entry_mode", ENTRY_MODES)
        elif t == "BILL_PAY":
            out["biller_category"] = _str(ev, "biller_category")
        elif t == "SALARY_CREDIT":
            out["source"] = _str(ev, "source")
        elif t == "REMITTANCE_IN":
            out["source_country"] = _str(ev, "source_country")


def validate_shape(ev) -> dict:
    """Validate a decoded JSON body. Returns the projected event.

    The projected event carries "_ts" (epoch seconds) next to the original "ts" string.
    """
    if not isinstance(ev, dict):
        raise Invalid("MALFORMED_JSON")
    session_id = _str(ev, "session_id")
    seq = _int(ev, "seq", 1)
    t = _req(ev, "type")
    if not isinstance(t, str):
        raise Invalid("INVALID_FIELD")
    if t not in EVENT_TYPES:
        raise Invalid("UNKNOWN_TYPE")
    ts = _req(ev, "ts")
    ts_epoch = parse_ts(ts)
    received = _req(ev, "received_at")
    rec_epoch = parse_ts(received)
    if rec_epoch < ts_epoch:
        # "Never earlier than ts" (§7.2): an impossible value.
        raise Invalid("INVALID_FIELD")
    out = {"session_id": session_id, "seq": seq, "type": t, "ts": ts}
    _fields(t, ev, out)
    out["_ts"] = ts_epoch
    return out


def validate_accounts(ev: dict, accounts: dict) -> None:
    """Session-dependent check: UNKNOWN_ACCOUNT (§8.4)."""
    t = ev["type"]
    if t in MONEY:
        if ev["account_id"] not in accounts:
            raise Invalid("UNKNOWN_ACCOUNT")
        if t == "TRANSFER" and ev["rail"] == "INTERNAL":
            if ev["counterparty"]["account_id"] not in accounts:
                raise Invalid("UNKNOWN_ACCOUNT")
