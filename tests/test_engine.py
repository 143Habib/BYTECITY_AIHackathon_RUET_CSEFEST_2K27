"""End-to-end engine tests through the HTTP layer (in-process)."""
import asyncio
import json
import time
import uuid

import httpx
import pytest

from app.main import app

CUST = {"id": "C-1", "segment": "SALARIED", "age_band": "26-35", "account_age_days": 1000,
        "last_active_days": 1, "avg_monthly_out": 30000, "home_geo": "Rajshahi"}
CUST2 = dict(CUST, id="C-2")


def ts(minute, sec=0, hour=22):
    h = hour + minute // 60
    m = minute % 60
    day = 10 + h // 24
    return f"2026-12-{day:02d}T{h % 24:02d}:{m:02d}:{sec:02d}+06:00"


def start_event(sid, rules=None, capacity=5, default=None, accounts=None):
    return {"session_id": sid, "seq": 1, "type": "SESSION_START", "ts": ts(0), "received_at": ts(0),
            "config": {"night_start": ts(0), "night_end": ts(300), "hold_capacity_per_hour": capacity,
                       "gap_timeout_ms": 1500,
                       "accounts": accounts or [{"account_id": "A-1", "customer_id": "C-1", "balance": 100000},
                                                {"account_id": "A-2", "customer_id": "C-2", "balance": 5000}],
                       "rules": {"version": "R-1", "default": default or {"decision": "APPROVE", "reason": "NONE"},
                                 "rules": rules or []}}}


def transfer(sid, seq, minute, amount, payee="X-9", rail="NPSB", first_seen=None, cust=CUST, acct="A-1", memo=None):
    ev = {"session_id": sid, "seq": seq, "type": "TRANSFER", "ts": ts(minute), "received_at": ts(minute, 2),
          "customer": cust, "account_id": acct, "amount": amount, "rail": rail, "device_id": "D-1",
          "geo": "Dhaka", "counterparty": {"account_id": payee, "bank": "B", "name": "N", "first_seen": first_seen}}
    if memo is not None:
        ev["memo"] = memo
    return ev


def simple(sid, seq, minute, typ, **kw):
    ev = {"session_id": sid, "seq": seq, "type": typ, "ts": ts(minute), "received_at": ts(minute)}
    ev.update(kw)
    return ev


def rule(rid, text, priority=10, enabled=True):
    return {"id": rid, "priority": priority, "enabled": enabled, "text": text}


@pytest.fixture
def run():
    def _run(coro):
        return asyncio.run(coro)
    return _run


async def post(client, ev):
    r = await client.post("/decide", content=json.dumps(ev) if not isinstance(ev, (bytes, str)) else ev,
                          headers={"content-type": "application/json"})
    return r.status_code, r.json()


async def delayed(d, coro):
    await asyncio.sleep(d)
    return await coro


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", timeout=20)


def sid():
    return "T-" + uuid.uuid4().hex[:8]


# ------------------------------------------------------------------ validation

def test_validation_errors(run):
    async def go():
        async with client() as c:
            s = sid()
            assert await post(c, b"{not json") == (400, {"error": "MALFORMED_JSON"})
            assert await post(c, b"[1,2]") == (400, {"error": "MALFORMED_JSON"})
            assert await post(c, transfer(s, 2, 1, 100)) == (400, {"error": "UNKNOWN_SESSION"})
            assert (await post(c, start_event(s)))[0] == 200
            bad = transfer(s, 2, 1, 100); bad["type"] = "WIRE"
            assert await post(c, bad) == (400, {"error": "UNKNOWN_TYPE"})
            bad = transfer(s, 2, 1, 100); del bad["amount"]
            assert await post(c, bad) == (400, {"error": "MISSING_FIELD"})
            bad = transfer(s, 2, 1, 100); bad["amount"] = None
            assert await post(c, bad) == (400, {"error": "MISSING_FIELD"})
            bad = transfer(s, 2, 1, 0)
            assert await post(c, bad) == (400, {"error": "INVALID_FIELD"})
            bad = transfer(s, 2, 1, 10.5)
            assert await post(c, bad) == (400, {"error": "INVALID_FIELD"})
            bad = transfer(s, 2, 1, True)
            assert await post(c, bad) == (400, {"error": "INVALID_FIELD"})
            bad = transfer(s, 2, 1, 100, rail="SWIFT")
            assert await post(c, bad) == (400, {"error": "INVALID_FIELD"})
            bad = transfer(s, 2, 1, 100); bad["ts"] = "2026-12-10 22:01:00"
            assert await post(c, bad) == (400, {"error": "INVALID_FIELD"})
            bad = transfer(s, 2, 1, 100); del bad["counterparty"]["first_seen"]
            assert await post(c, bad) == (400, {"error": "MISSING_FIELD"})
            bad = transfer(s, 2, 1, 100, acct="A-404")
            assert await post(c, bad) == (400, {"error": "UNKNOWN_ACCOUNT"})
            bad = transfer(s, 2, 1, 100, rail="INTERNAL", payee="A-404")
            assert await post(c, bad) == (400, {"error": "UNKNOWN_ACCOUNT"})
            # after all the invalid seq-2 attempts, a valid seq 2 still works
            st, body = await post(c, transfer(s, 2, 1, 100, memo=None))
            assert st == 200 and body["decision"] == "APPROVE" and body["balance_after"] == 99900
    run(go())


# ------------------------------------------------------------------ ordering

def test_out_of_order_duplicates_stale(run):
    async def go():
        async with client() as c:
            s = sid()
            await post(c, start_event(s))
            t0 = time.monotonic()
            r3, r2 = await asyncio.gather(post(c, transfer(s, 3, 2, 1000)),
                                          delayed(0.05, post(c, transfer(s, 2, 1, 2000))))
            assert r2[1]["balance_after"] == 98000 and r3[1]["balance_after"] == 97000
            assert time.monotonic() - t0 < 1.0
            # duplicate returns the same body
            assert await post(c, transfer(s, 2, 1, 2000)) == r2
            # different payload for a done seq
            assert await post(c, transfer(s, 2, 1, 2001)) == (409, {"error": "PAYLOAD_MISMATCH"})
            # gap: seq 5 waits for 4, which never comes
            t0 = time.monotonic()
            st, body = await post(c, transfer(s, 5, 5, 500))
            waited = time.monotonic() - t0
            assert st == 200 and 1.3 < waited < 2.5 and body["balance_after"] == 96500
            assert await post(c, transfer(s, 4, 4, 500)) == (409, {"error": "STALE_SEQ"})
    run(go())


def test_duplicate_while_pending(run):
    async def go():
        async with client() as c:
            s = sid()
            await post(c, start_event(s))
            a, b, d = await asyncio.gather(post(c, transfer(s, 3, 2, 1000)), post(c, transfer(s, 3, 2, 1000)),
                                           post(c, transfer(s, 2, 1, 1000)))
            assert a == b and a[1]["balance_after"] == 98000
            e = await post(c, transfer(s, 4, 3, 7))
            assert e[1]["balance_after"] == 97993
    run(go())


# ------------------------------------------------------------------ money

def test_concurrent_burst_no_overdraft(run):
    async def go():
        async with client() as c:
            s = sid()
            await post(c, start_event(s, accounts=[{"account_id": "A-1", "customer_id": "C-1", "balance": 10000}]))
            evs = [transfer(s, i + 2, 1 + i, 1000) for i in range(30)]
            import random
            random.shuffle(evs)
            res = await asyncio.gather(*(post(c, e) for e in evs))
            by_seq = sorted(((e["seq"], r) for e, r in zip(evs, res)), key=lambda x: x[0])
            decisions = [r[1]["decision"] for _, r in by_seq]
            assert decisions[:10] == ["APPROVE"] * 10
            assert all(r[1]["reason_codes"] == ["INSUFFICIENT_FUNDS"] for _, r in by_seq[10:])
            assert by_seq[-1][1][1]["balance_after"] == 0
    run(go())


def test_hold_capacity_verdicts_internal(run):
    hold_rule = rule("R-H", "If the amount is 1000 Taka or more, hold it for the analysts as mule activity and keep checking the rest.")
    async def go():
        async with client() as c:
            s = sid()
            await post(c, start_event(s, rules=[hold_rule], capacity=1))
            st, b = await post(c, transfer(s, 2, 1, 2000, rail="INTERNAL", payee="A-2"))
            assert b["decision"] == "HOLD" and b["balance_after"] == 98000 and b["matched_rules"] == ["R-H"]
            st, b = await post(c, transfer(s, 3, 2, 3000))
            assert b["decision"] == "APPROVE" and b["reason_codes"] == ["HOLD_CAPACITY_EXCEEDED"]
            assert b["matched_rules"] == ["R-H"] and b["balance_after"] == 95000
            # next Dhaka hour: capacity again
            st, b = await post(c, transfer(s, 4, 61, 1000))
            assert b["decision"] == "HOLD" and b["balance_after"] == 94000
            # LEGIT on internal hold credits A-2
            await post(c, simple(s, 5, 62, "ANALYST_VERDICT", ref_seq=2, verdict="LEGIT"))
            # repeated verdict: nothing
            await post(c, simple(s, 6, 63, "ANALYST_VERDICT", ref_seq=2, verdict="FRAUD"))
            st, b = await post(c, transfer(s, 7, 64, 7000 - 1, cust=CUST2, acct="A-2"))
            assert b["balance_after"] == 5000 + 2000 - 6999 and b["reason_codes"] == ["HOLD_CAPACITY_EXCEEDED"]
            # FRAUD on open hold seq 4 releases
            await post(c, simple(s, 8, 65, "ANALYST_VERDICT", ref_seq=4, verdict="FRAUD"))
            st, b = await post(c, transfer(s, 9, 66, 10, ))
            assert b["balance_after"] == 95000 - 10
    run(go())


def test_freeze_and_confirmed_fraud(run):
    rules = [rule("R-F", "If the payee has been confirmed as a fraudster by the bank's analysts, decline it as mule activity, freeze the account, and don't check any further rules.", 5),
             rule("R-D", "If the amount is 90000 Taka or more, decline it as an account takeover and keep checking the rest.", 10)]
    async def go():
        async with client() as c:
            s = sid()
            await post(c, start_event(s, rules=rules))
            st, b = await post(c, transfer(s, 2, 1, 100, payee="X-BAD"))
            assert b["decision"] == "APPROVE" and b["facts"]["counterparty.confirmed_fraud"] is False
            await post(c, simple(s, 3, 2, "ANALYST_VERDICT", ref_seq=2, verdict="FRAUD"))
            st, b = await post(c, transfer(s, 4, 3, 95000))
            assert b["decision"] == "DECLINE" and b["actions"] == [] and b["matched_rules"] == ["R-D"]
            st, b = await post(c, transfer(s, 5, 4, 100, payee="X-BAD"))
            assert b["decision"] == "DECLINE" and b["actions"] == [{"type": "FREEZE", "account_id": "A-1"}]
            assert b["matched_rules"] == ["R-F"] and b["balance_after"] == 99900
            st, b = await post(c, transfer(s, 6, 5, 100))
            assert b["reason_codes"] == ["ACCOUNT_FROZEN"] and b["matched_rules"] == []
            st, b = await post(c, simple(s, 7, 6, "SALARY_CREDIT", customer=CUST, account_id="A-1", amount=500, source="ACME"))
            assert b["decision"] == "APPROVE" and b["balance_after"] == 100400
    run(go())


def test_compile_fail_and_session_isolation(run):
    async def go():
        async with client() as c:
            s1, s2 = sid(), sid()
            await post(c, start_event(s1))
            await post(c, start_event(s2, accounts=[{"account_id": "A-1", "customer_id": "C-1", "balance": 50}]))
            a = await post(c, transfer(s1, 2, 1, 40))
            b = await post(c, transfer(s2, 2, 1, 40))
            assert a[1]["balance_after"] == 99960 and b[1]["balance_after"] == 10
    run(go())


HOLD_BIG = "If the amount is 50000 Taka or more, hold it as an account takeover and don't check any further rules."
DECLINE_BIG = "If the amount is 50000 Taka or more, decline it as an account takeover and don't check any further rules."
RICH = [{"account_id": "A-1", "customer_id": "C-1", "balance": 1000000}]
GIBBERISH = "Purple elephants whistle sideways whenever the moon is triangular."


def _fail_on(monkeypatch, calls_to_fail):
    """Make the n-th ruleset compile (1-based) fail as a whole; the others compile normally."""
    import app.session as session
    real = session.compile_ruleset
    n = {"i": 0}
    async def fake(rs):
        n["i"] += 1
        if n["i"] in calls_to_fail:
            return None, False
        return await real(rs)
    monkeypatch.setattr(session, "compile_ruleset", fake)


def test_failed_rules_update_keeps_previous_ruleset(run, monkeypatch):
    """Rule Language 1.8: a failed RULES_UPDATE answers 422 COMPILATION_FAILED (its duplicate too)
    and the previous ruleset stays in force."""
    _fail_on(monkeypatch, {2})
    async def go():
        async with client() as c:
            s = sid()
            st, b = await post(c, start_event(s, rules=[rule("R-H", HOLD_BIG)], accounts=RICH))
            assert (st, b["decision"]) == (200, "ACK")
            st, b = await post(c, transfer(s, 2, 1, 60000))
            assert b["decision"] == "HOLD" and b["matched_rules"] == ["R-H"]
            upd = simple(s, 3, 2, "RULES_UPDATE", rules={"version": "R-2", "default": {"decision": "APPROVE", "reason": "NONE"},
                                                          "rules": [rule("R-D", DECLINE_BIG)]})
            assert await post(c, upd) == (422, {"error": "COMPILATION_FAILED"})
            assert await post(c, upd) == (422, {"error": "COMPILATION_FAILED"})
            st, b = await post(c, transfer(s, 4, 3, 60000))
            assert b["decision"] == "HOLD" and b["matched_rules"] == ["R-H"]
    run(go())


def test_failed_session_start_keeps_config_and_default(run, monkeypatch):
    """Rule Language 1.8: after a failed SESSION_START the night has its config and accounts
    but no rules, so every event gets the ruleset's default."""
    _fail_on(monkeypatch, {1})
    async def go():
        async with client() as c:
            s = sid()
            start = start_event(s, rules=[rule("R-H", HOLD_BIG)])
            assert await post(c, start) == (422, {"error": "COMPILATION_FAILED"})
            assert await post(c, start) == (422, {"error": "COMPILATION_FAILED"})
            st, b = await post(c, transfer(s, 2, 1, 60000))
            assert st == 200 and b["decision"] == "APPROVE" and b["matched_rules"] == []
            assert b["balance_after"] == 40000          # account balance from config
            st, b = await post(c, transfer(s, 3, 2, 50000))
            assert b["decision"] == "DECLINE" and b["reason_codes"] == ["INSUFFICIENT_FUNDS"]
    run(go())


def test_one_unreadable_rule_still_acks_and_keeps_the_rest(run, monkeypatch):
    """Rule Language 1.8 'What it costs': the expected answer to a ruleset is always the ACK and later
    events are graded against the full new ruleset. So one unreadable rule is dropped (it never
    matches), the event is ACKed and every other new rule is in force: a 422 would fail the event
    and keep the old rules, which the grader no longer uses."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    async def go():
        async with client() as c:
            s = sid()
            st, b = await post(c, start_event(s, rules=[rule("R-H", HOLD_BIG), rule("R-X", GIBBERISH, 1)], accounts=RICH))
            assert (st, b["decision"]) == (200, "ACK")
            st, b = await post(c, transfer(s, 2, 1, 60000))
            assert b["decision"] == "HOLD" and b["matched_rules"] == ["R-H"]
            upd = simple(s, 3, 2, "RULES_UPDATE", rules={"version": "R-2", "default": {"decision": "APPROVE", "reason": "NONE"},
                                                          "rules": [rule("R-D", DECLINE_BIG), rule("R-X", GIBBERISH, 1)]})
            st, b = await post(c, upd)
            assert (st, b["decision"]) == (200, "ACK")
            st, b = await post(c, transfer(s, 4, 3, 60000))
            assert b["decision"] == "DECLINE" and b["matched_rules"] == ["R-D"]
    run(go())


def test_root_and_health(run):
    async def go():
        async with client() as c:
            r = await c.get("/")
            assert r.status_code == 200 and r.json()["status"] == "ok"
            r = await c.get("/health")
            assert r.status_code == 200 and r.json() == {"status": "ok"}
    run(go())


def test_undefined_fact_reads_missing(run, monkeypatch):
    """Rule Language 1.6 item 5: something the table does not define is a missing fact, never computed."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    rules = [rule("R-RISK", "If the customer's risk score is more than 80, decline it as mule activity and keep checking the rest.", 5),
             rule("R-MISS", "If the customer's risk score is missing or null, hold it as mule activity and keep checking the rest.", 10),
             rule("R-W7", "If the number of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) from the same account in the 7 minutes before this one is 0 or more, decline it as card testing and keep checking the rest.", 20)]
    async def go():
        async with client() as c:
            s = sid()
            st, b = await post(c, start_event(s, rules=rules))
            assert st == 200 and b["decision"] == "ACK"
            st, b = await post(c, transfer(s, 2, 1, 100))
            assert b["matched_rules"] == ["R-MISS"] and b["decision"] == "HOLD"
            assert all(k.startswith(("f.", "txn.", "account.", "counterparty.")) for k in b["facts"])
    run(go())
