"""Condition evaluation (Rule Language §1.3, §1.4).

Every condition is exactly true or false. A leaf is false when the fact is missing,
null or of a type the operator/value does not accept (is_missing excepted).
"""
from __future__ import annotations

import unicodedata


def jtype(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "num"
    if isinstance(v, str):
        return "str"
    if isinstance(v, list):
        return "list"
    if isinstance(v, dict):
        return "obj"
    return "other"


def _eq(a, b) -> bool:
    return jtype(a) == jtype(b) and a == b


def _norm(s: str) -> str:
    return unicodedata.normalize("NFC", s).lower()


def eval_leaf(op: str, fact, value) -> bool:
    if op == "is_missing":
        return fact is None
    if fact is None:
        return False
    ft = jtype(fact)
    if op == "eq":
        return _eq(fact, value)
    if op == "neq":
        return jtype(value) == ft and fact != value
    if op in ("gt", "gte", "lt", "lte"):
        if ft != "num" or jtype(value) != "num":
            return False
        if op == "gt":
            return fact > value
        if op == "gte":
            return fact >= value
        if op == "lt":
            return fact < value
        return fact <= value
    if op in ("in", "not_in"):
        if not isinstance(value, list):
            return False
        hit = any(_eq(fact, el) for el in value)
        return hit if op == "in" else not hit
    if op == "contains_any":
        if ft != "str" or not isinstance(value, list):
            return False
        f = _norm(fact)
        for el in value:
            if isinstance(el, str) and _norm(el) in f:
                return True
        return False
    return False


def evaluate(cond: dict, lookup) -> bool:
    """lookup(fact_name) -> value or None (memoised by caller)."""
    if "all" in cond:
        return all(evaluate(c, lookup) for c in cond["all"])
    if "any" in cond:
        return any(evaluate(c, lookup) for c in cond["any"])
    if "not" in cond:
        return not evaluate(cond["not"], lookup)
    return eval_leaf(cond["op"], lookup(cond["fact"]), cond.get("value"))


def facts_of(cond: dict, out: list) -> list:
    """All fact names a condition reads, in first-seen order."""
    if "all" in cond or "any" in cond:
        for c in cond.get("all", cond.get("any", [])):
            facts_of(c, out)
    elif "not" in cond:
        facts_of(cond["not"], out)
    else:
        f = cond["fact"]
        if f not in out:
            out.append(f)
    return out
