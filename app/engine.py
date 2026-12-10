"""Per-night bank state and the decision pipeline (Problem Statement §10).

Night.apply() is synchronous: once an event is handed to it, its money effect,
history entry and stored response are committed in one step, so no other event of
the same night can interleave (the asyncio sequencer calls it strictly in seq order).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from .evaluator import evaluate, facts_of
from .features import KNOWN_FACTS, fact_value, _typed
from .validation import DHAKA, MONEY_IN, MONEY_OUT

ACK = {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}

SEVERITY = {"APPROVE": 0, "HOLD": 1, "DECLINE": 2}


def ack():
    return 200, {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}


class LiveRules:
    """A compiled ruleset ready to run."""

    def __init__(self, default: dict, rules: list, version: str = ""):
        self.version = version
        self.default = default
        enabled = [r for r in rules if r["enabled"]]
        enabled.sort(key=lambda r: (r["priority"], r["id"]))
        self.rules = enabled
        names: list = []
        for r in enabled:
            facts_of(r["when"], names)
        # Graded facts: keyword-table names only, never event.* (§8.2).
        self.fact_names = [n for n in names if n in KNOWN_FACTS]


def reduce_outcome(matched: list, default: dict):
    """Combine matched rules into (decision, reason_codes).

    The documents say rules are evaluated in priority order and a matching stop rule
    ends evaluation, and that FREEZE fires when "the final decision is DECLINE and any
    matched DECLINE rule has freeze". We therefore take the most severe decision among
    the matched rules (DECLINE > HOLD > APPROVE) and report the reasons of the matched
    rules in evaluation order, de-duplicated, without NONE.
    """
    if not matched:
        return default["decision"], [default["reason"]]
    decision = max((r["then"]["decision"] for r in matched), key=lambda d: SEVERITY[d])
    reasons = []
    for r in matched:
        rc = r["then"]["reason"]
        if rc != "NONE" and rc not in reasons:
            reasons.append(rc)
    return decision, reasons or ["NONE"]


class Night:
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.started = False
        self.capacity = 0
        self.gap_timeout_ms = 1500
        self.available: dict[str, int] = {}
        self.frozen: set[str] = set()
        self.holds: dict[int, dict] = {}            # seq -> open/closed hold record
        self.hold_count = defaultdict(int)           # (date, hour) -> final HOLDs
        self.fraud_payees: set = set()
        self.history: list[dict] = []
        self.processed: dict[int, dict] = {}         # seq -> projected event
        self.decisions: dict[int, str] = {}          # seq -> decision of a 200 response
        self.rules: LiveRules | None = None

    # ------------------------------------------------------------ ctx for features
    def available_of(self, account_id):
        return self.available.get(account_id)

    class _Ctx:
        def __init__(self, night):
            self.history = night.history
            self.fraud_payees = night.fraud_payees
            self.available = night.available_of

    # ------------------------------------------------------------ setup
    def start(self, config: dict):
        self.started = True
        self.capacity = config["hold_capacity_per_hour"]
        self.gap_timeout_ms = config["gap_timeout_ms"]
        for a in config["accounts"]:
            self.available[a["account_id"]] = a["balance"]

    # ------------------------------------------------------------ main entry
    def apply(self, ev: dict, compiled: LiveRules | None = None, compile_failed=False):
        """Process one in-order event. Returns (status, body)."""
        t = ev["type"]
        seq = ev["seq"]
        try:
            if t == "SESSION_START":
                self.start(ev["config"])
                if compile_failed:
                    r = ev["config"]["rules"]
                    self.rules = LiveRules(r["default"], [], r.get("version", ""))
                    return 422, {"error": "COMPILATION_FAILED"}
                self.rules = compiled
                return ack()
            if t == "RULES_UPDATE":
                if compile_failed:
                    return 422, {"error": "COMPILATION_FAILED"}
                self.rules = compiled
                return ack()
            if t == "ANALYST_VERDICT":
                self._verdict(ev)
                return ack()
            if t in MONEY_IN:
                return self._money_in(ev)
            if t in MONEY_OUT:
                return self._money_out(ev)
            return ack()
        finally:
            self.processed[seq] = ev
            self.history.append(ev)

    # ------------------------------------------------------------ money in
    def _money_in(self, ev):
        acct = ev["account_id"]
        self.available[acct] = self.available.get(acct, 0) + ev["amount"]
        self.decisions[ev["seq"]] = "APPROVE"
        return 200, {
            "decision": "APPROVE", "reason_codes": ["NONE"], "matched_rules": [], "actions": [],
            "balance_after": self.available[acct], "facts": {},
            "explanation": f"APPROVE: incoming {ev['type']} of {ev['amount']} credited to {acct}.",
        }

    # ------------------------------------------------------------ money out
    def _money_out(self, ev):
        acct = ev["account_id"]
        amount = ev["amount"]
        seq = ev["seq"]
        if acct in self.frozen:
            return self._final(ev, "DECLINE", ["ACCOUNT_FROZEN"], [], [], None,
                               f"DECLINE: account {acct} is frozen.")
        if self.available.get(acct, 0) < amount:
            return self._final(ev, "DECLINE", ["INSUFFICIENT_FUNDS"], [], [], None,
                               f"DECLINE: available balance {self.available.get(acct, 0)} "
                               f"is lower than amount {amount}.")

        rules = self.rules or LiveRules({"decision": "APPROVE", "reason": "NONE"}, [])
        ctx = self._Ctx(self)
        cache: dict = {}

        def lookup(name):
            if name not in cache:
                cache[name] = fact_value(name, ev, ctx)
            return cache[name]

        # Facts of every enabled rule, computed before any short-circuit.
        facts = {n: lookup(n) for n in rules.fact_names}

        matched = []
        for r in rules.rules:
            if evaluate(r["when"], lookup):
                matched.append(r)
                if r["stop"]:
                    break
        decision, reasons = reduce_outcome(matched, rules.default)
        matched_ids = [r["id"] for r in matched]

        note = ""
        if decision == "HOLD":
            dt = datetime.fromtimestamp(ev["_ts"], DHAKA)
            bucket = (dt.date().isoformat(), dt.hour)
            if self.hold_count[bucket] >= self.capacity:
                decision, reasons = "APPROVE", ["HOLD_CAPACITY_EXCEEDED"]
                note = " Hold capacity for this hour is used up, so it is approved."
            else:
                self.hold_count[bucket] += 1

        actions = []
        if decision == "DECLINE" and any(
                r["then"]["decision"] == "DECLINE" and r["then"].get("freeze") for r in matched):
            actions = [{"type": "FREEZE", "account_id": acct}]

        if matched:
            why = f"{decision} by {', '.join(matched_ids)} ({', '.join(reasons)})"
        else:
            why = f"{decision}: no rule matched, ruleset default"
        if facts:
            why += "; facts: " + ", ".join(f"{k}={_fmt(v)}" for k, v in facts.items())
        why += "." + note
        return self._final(ev, decision, reasons, matched_ids, actions, facts, why)

    def _final(self, ev, decision, reasons, matched_ids, actions, facts, explanation):
        acct = ev["account_id"]
        amount = ev["amount"]
        seq = ev["seq"]
        if decision == "APPROVE":
            self.available[acct] -= amount
            if ev["type"] == "TRANSFER" and ev["rail"] == "INTERNAL":
                to = ev["counterparty"]["account_id"]
                self.available[to] = self.available.get(to, 0) + amount
        elif decision == "HOLD":
            self.available[acct] -= amount
            self.holds[seq] = {"account": acct, "amount": amount, "open": True,
                               "internal_to": ev["counterparty"]["account_id"]
                               if ev["type"] == "TRANSFER" and ev["rail"] == "INTERNAL" else None}
        for a in actions:
            self.frozen.add(a["account_id"])
        self.decisions[seq] = decision
        body = {
            "decision": decision, "reason_codes": reasons, "matched_rules": matched_ids,
            "actions": actions, "balance_after": self.available[acct],
        }
        if facts is not None:
            body["facts"] = facts
        else:
            body["facts"] = {}
        body["explanation"] = explanation
        return 200, body

    # ------------------------------------------------------------ verdicts
    def _verdict(self, ev):
        ref = ev["ref_seq"]
        if ref >= ev["seq"]:
            return  # still in the future
        target = self.processed.get(ref)
        if target is None:
            return  # never processed / given up
        hold = self.holds.get(ref)
        if hold is not None and hold["open"] and self.decisions.get(ref) == "HOLD":
            hold["open"] = False
            if ev["verdict"] == "FRAUD":
                self.available[hold["account"]] += hold["amount"]
            else:
                if hold["internal_to"] is not None:
                    to = hold["internal_to"]
                    self.available[to] = self.available.get(to, 0) + hold["amount"]
        if ev["verdict"] == "FRAUD" and target["type"] == "TRANSFER":
            self.fraud_payees.add(_typed(target["counterparty"]["account_id"]))


def _fmt(v):
    if v is True:
        return "true"
    if v is False:
        return "false"
    if v is None:
        return "null"
    return str(v)
