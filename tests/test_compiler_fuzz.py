"""Fuzz: single-leaf phrasings combined with groupings (both/either/not/lists) and outcome placements.

Every generated rule must compile to the composed AST (all-in-all / any-in-any flattened)."""
import json
import random

import pytest

from app.compiler import compile_rule_text

LEAVES = [
 ("the amount is at least 20000 Taka", {"fact": "event.amount", "op": "gte", "value": 20000}),
 ("the customer is a student", {"fact": "event.customer.segment", "op": "eq", "value": "STUDENT"}),
 ("the payee is new to this customer", {"fact": "counterparty.is_new", "op": "eq", "value": True}),
 ("the customer's SIM was swapped 60 minutes ago or less", {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60}),
 ("the payment is sent by RTGS", {"fact": "event.rail", "op": "eq", "value": "RTGS"}),
 ('the memo contains any of these, ignoring case: "gift", "loan"', {"fact": "event.memo", "op": "contains_any", "value": ["gift", "loan"]}),
 ("the number of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) from the same account in the 10 minutes before this one is 3 or more",
  {"fact": "f.out_count_10m", "op": "gte", "value": 3}),
 ("the customer has failed to log in 2 or more times in the 45 minutes before this event", {"fact": "f.failed_logins_45m", "op": "gte", "value": 2}),
 ('the merchant country is none of these: "BD", "IN"', {"fact": "event.merchant.country", "op": "not_in", "value": ["BD", "IN"]}),
 ("the hour of the transaction in Dhaka is less than 5", {"fact": "txn.hour", "op": "lt", "value": 5}),
 ("the account balance is less than 1000 Taka", {"fact": "account.balance", "op": "lt", "value": 1000}),
 ("the memo is missing or null", {"fact": "event.memo", "op": "is_missing", "value": None}),
 ('the payee bank is something other than "Sonali Bank"', {"fact": "event.counterparty.bank", "op": "neq", "value": "Sonali Bank"}),
 ("the payee has been confirmed as fraud", {"fact": "counterparty.confirmed_fraud", "op": "eq", "value": True}),
 ("the customer was last active 180 days ago or more", {"fact": "event.customer.last_active_days", "op": "gte", "value": 180}),
 ("the transaction is outside the customer's home area", {"fact": "txn.geo_is_home", "op": "eq", "value": False}),
 ("the payee was added as a beneficiary 30 minutes ago or less", {"fact": "counterparty.mins_since_beneficiary_add", "op": "lte", "value": 30}),
 ("the customer is aged 60 or more", {"fact": "event.customer.age_band", "op": "eq", "value": "60+"}),
 ("the largest card payment on this card in the 30 minutes before this one is 20000 Taka or more", {"fact": "f.card_max_30m", "op": "gte", "value": 20000}),
 ("3 or more different accounts sent transfers to this payee in the 30 minutes before this one, including this one", {"fact": "f.cp_senders_30m", "op": "gte", "value": 3}),
]
OUTCOMES = [
 ("hold it for the analysts as mule activity, and keep checking the rest", ("HOLD", "MULE_ACTIVITY", False), False),
 ("decline it as an account takeover and freeze the account, and don't check any further rules", ("DECLINE", "ACCOUNT_TAKEOVER", True), True),
 ("approve it with no fraud reason and keep checking the rest", ("APPROVE", "NONE", False), False),
 ("decline it as card testing and don't check any further rules", ("DECLINE", "CARD_TESTING", False), True),
 ("hold it as a social engineering scam and keep checking the rest", ("HOLD", "SOCIAL_ENGINEERING_SCAM", False), False),
]


def group(rng, depth):
    """Return (text, ast, kind) where kind tells if the text is safe to embed bare."""
    r = rng.random()
    if depth >= 2 or r < 0.35:
        t, a = rng.choice(LEAVES)
        return t, a, "leaf"
    if r < 0.55:
        (t1, a1, _), (t2, a2, _) = group(rng, depth + 1), group(rng, depth + 1)
        if _ != "leaf":
            pass
        return f"both {t1} and {t2}", {"all": [a1, a2]}, "both"
    if r < 0.75:
        (t1, a1, k1), (t2, a2, k2) = group(rng, depth + 1), group(rng, depth + 1)
        return f"either {t1} or {t2}", {"any": [a1, a2]}, "either"
    if r < 0.88:
        t1, a1, k1 = group(rng, depth + 1)
        return f"it is not the case that {t1}", {"not": a1}, "not"
    n = rng.choice([2, 3])
    items = [rng.choice(LEAVES) for _ in range(n)]
    kw = rng.choice(["all", "any"])
    head = "all of these are true:" if kw == "all" else "any one of these is true:"
    return head + " " + "; ".join(t for t, _ in items), {kw: [a for _, a in items]}, "list"


def rule(rng):
    k = rng.choice([1, 2, 2, 3])
    parts = [group(rng, 1) for _ in range(k)]
    # a list must be last (it runs to the end of the condition)
    lists = [p for p in parts if p[2] == "list"]
    parts = [p for p in parts if p[2] != "list"] + lists[:1]
    if len(parts) == 1:
        ctext, cast = parts[0][0], parts[0][1]
    else:
        ctext = ", and ".join(p[0] for p in parts) if len(parts) > 2 else " and ".join(p[0] for p in parts)
        if len(parts) > 2:
            ctext = ", ".join(p[0] for p in parts[:-1]) + ", and " + parts[-1][0]
            ctext = f"all of these are true: " + "; ".join(p[0] for p in parts) if any(p[2] != 'leaf' for p in parts) else ctext
        cast = {"all": [p[1] for p in parts]}
    out, then, stop = rng.choice(OUTCOMES)
    form = rng.choice([0, 1])
    if form == 0:
        text = f"If {ctext}, {out}."
    else:
        o = out[0].upper() + out[1:]
        text = f"{o}, when {ctext}."
    return text, cast, then, stop


def norm(a):
    """Flatten all-in-all / any-in-any so equivalent shapes compare equal."""
    if "all" in a or "any" in a:
        k = "all" if "all" in a else "any"
        kids = []
        for c in a[k]:
            c = norm(c)
            if k in c and len(c) == 1:
                kids.extend(c[k])
            else:
                kids.append(c)
        return {k: kids}
    if "not" in a:
        return {"not": norm(a["not"])}
    return a




@pytest.mark.parametrize("seed", range(8))
def test_fuzz_compositions(seed):
    rng = random.Random(seed)
    bad = []
    for _ in range(150):
        text, cast, then, stop = rule(rng)
        r = compile_rule_text(text)
        got = (norm(r["when"]), (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]), r["stop"])
        if got != (norm(cast), then, stop):
            bad.append((text, json.dumps(r["when"])))
    assert not bad, bad[:3]
