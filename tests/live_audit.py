"""Live black-box audit of a deployed Night Watch: engine, validation and sequencing.

    python tests/live_audit.py https://bytecity-night-watch-bd58.onrender.com

Expectations come from the Problem Statement and Rule Language, not from the code.
Prints "passed checks: N; failures: 0" when everything is right."""
import asyncio, json, sys, uuid, httpx

BASE = sys.argv[1].rstrip("/")
FAILS = []
PASSES = 0


def ts(h, m, s=0):
    d = 10 if h < 24 else 11
    return f"2026-12-{d}T{h % 24:02d}:{m:02d}:{s:02d}+06:00"


C1 = {"id": "C-1", "segment": "ELDERLY", "age_band": "60+", "account_age_days": 900, "last_active_days": 2,
      "avg_monthly_out": 20000, "home_geo": "Rajshahi"}
C2 = dict(C1, id="C-2", segment="SALARIED", age_band="26-35", avg_monthly_out=0)


class Night:
    def __init__(self, c, rules, cap=1, accounts=None):
        self.c, self.sid, self.seq = c, "AUD-" + uuid.uuid4().hex[:8], 0
        self.rules, self.cap = rules, cap
        self.accounts = accounts or [{"account_id": "A-1", "customer_id": "C-1", "balance": 100000},
                                     {"account_id": "A-2", "customer_id": "C-2", "balance": 50000}]

    def ev(self, typ, h, m, seq=None, **kw):
        if seq is None:
            self.seq += 1
            seq = self.seq
        e = {"session_id": self.sid, "seq": seq, "type": typ, "ts": ts(h, m), "received_at": ts(h, m, 3)}
        e.update(kw)
        return e

    async def send(self, body):
        r = await self.c.post(BASE + "/decide", content=json.dumps(body) if not isinstance(body, str) else body,
                              headers={"content-type": "application/json"})
        try:
            return r.status_code, r.json()
        except Exception:
            return r.status_code, r.text

    async def start(self):
        return await self.send(self.ev("SESSION_START", 22, 0, config={
            "night_start": ts(22, 0), "night_end": ts(27, 0), "hold_capacity_per_hour": self.cap,
            "gap_timeout_ms": 1500, "accounts": self.accounts,
            "rules": {"version": "V", "default": {"decision": "APPROVE", "reason": "NONE"}, "rules": self.rules}}))

    def tr(self, h, m, amt, payee="X-9", rail="NPSB", cust=C1, acct="A-1", seq=None, **kw):
        e = self.ev("TRANSFER", h, m, seq=seq, customer=cust, account_id=acct, amount=amt, rail=rail, device_id="D-1",
                    geo="Dhaka", counterparty={"account_id": payee, "bank": "B", "name": "N", "first_seen": None})
        e.update(kw)
        return e


def check(name, got, **exp):
    global PASSES
    status, body = got
    bad = []
    for k, v in exp.items():
        if k == "status":
            if status != v:
                bad.append(f"status {status}!={v}")
        elif not isinstance(body, dict) or body.get(k) != v:
            bad.append(f"{k}={json.dumps(body.get(k) if isinstance(body, dict) else body)} expected {json.dumps(v)}")
    if bad:
        FAILS.append(f"{name}: " + "; ".join(bad))
    else:
        PASSES += 1


def rule(i, p, text, en=True):
    return {"id": i, "priority": p, "enabled": en, "text": text}


async def engine(c):
    # E1 hold capacity per Dhaka hour, verdicts, INTERNAL holds
    n = Night(c, [rule("R-H", 10, "If the amount is 30000 Taka or more, hold it for the analysts as a social engineering scam and keep checking the rest.")], cap=1)
    check("E1 start", await n.start(), status=200, decision="ACK")
    check("E1 hold#1", await n.send(n.tr(22, 5, 30000)), decision="HOLD", balance_after=70000, matched_rules=["R-H"])
    check("E1 hold#2 capacity", await n.send(n.tr(22, 59, 30000)), decision="APPROVE",
          reason_codes=["HOLD_CAPACITY_EXCEEDED"], matched_rules=["R-H"], balance_after=40000)
    check("E1 FRAUD release", await n.send(n.ev("ANALYST_VERDICT", 23, 0, ref_seq=2, verdict="FRAUD")), decision="ACK")
    check("E1 hour23 hold", await n.send(n.tr(23, 1, 30000, payee="X-8")), decision="HOLD", balance_after=40000)
    check("E1 hour23 cap used", await n.send(n.tr(23, 2, 30000, payee="X-8")), decision="APPROVE",
          reason_codes=["HOLD_CAPACITY_EXCEEDED"], balance_after=10000)
    # INTERNAL hold then LEGIT credits receiver (hour 24 = 00:xx next day)
    # money: A-1 now 10000; give salary then INTERNAL hold
    check("E1 salary", await n.send(n.ev("SALARY_CREDIT", 24, 2, customer=C1, account_id="A-1", amount=50000, source="ACME")),
          decision="APPROVE", balance_after=60000, reason_codes=["NONE"])
    s = n.seq + 1
    check("E1 internal hold", await n.send(n.tr(24, 3, 30000, rail="INTERNAL", payee="A-2")), decision="HOLD", balance_after=30000)
    check("E1 LEGIT", await n.send(n.ev("ANALYST_VERDICT", 24, 4, ref_seq=s, verdict="LEGIT")), decision="ACK")
    check("E1 A-2 credited", await n.send(n.ev("REMITTANCE_IN", 24, 5, customer=C2, account_id="A-2", amount=1, source_country="AE")),
          balance_after=80001)
    check("E1 A-1 still 30000", await n.send(n.ev("BILL_PAY", 24, 6, customer=C1, account_id="A-1", amount=1, biller_category="GAS")),
          decision="APPROVE", balance_after=29999)
    check("E1 verdict repeat no effect", await n.send(n.ev("ANALYST_VERDICT", 24, 7, ref_seq=s, verdict="FRAUD")), decision="ACK")
    check("E1 A-1 unchanged", await n.send(n.ev("BILL_PAY", 24, 8, customer=C1, account_id="A-1", amount=1, biller_category="GAS")),
          balance_after=29998)
    # verdict on a future seq / on non-money
    check("E1 verdict future", await n.send(n.ev("ANALYST_VERDICT", 24, 9, ref_seq=999, verdict="FRAUD")), decision="ACK")

    # E2 multiple matches, stop, freeze, disabled, facts
    n = Night(c, [
        rule("R-1", 10, "If the amount is 1000 Taka or more, hold it as an account takeover and keep checking the rest."),
        rule("R-2", 20, "If the amount is 5000 Taka or more, decline it as mule activity, freeze the account, and keep checking the rest."),
        rule("R-0", 20, "If the customer's SIM was swapped 60 minutes ago or less, approve it with no fraud reason and keep checking the rest."),
        rule("R-3", 30, "If the amount is 100 Taka or more, approve it with no fraud reason and don't check any further rules."),
        rule("R-4", 40, "If the amount is 1 Taka or more, decline it as card testing and don't check any further rules."),
        rule("R-X", 5, "If the number of failed logins of the customer in the 45 minutes before this one is 1 or more, decline it as card testing and don't check any further rules.", en=False),
    ])
    await n.start()
    check("E2 small", await n.send(n.tr(22, 1, 200)), decision="APPROVE", matched_rules=["R-3"], reason_codes=["NONE"],
          facts={"f.mins_since_sim_swap": None})
    check("E2 hold", await n.send(n.tr(22, 2, 2000)), decision="HOLD", matched_rules=["R-1", "R-3"], reason_codes=["ACCOUNT_TAKEOVER"])
    check("E2 decline+freeze", await n.send(n.tr(22, 3, 6000)), decision="DECLINE", matched_rules=["R-1", "R-2", "R-3"],
          reason_codes=["ACCOUNT_TAKEOVER", "MULE_ACTIVITY"], actions=[{"type": "FREEZE", "account_id": "A-1"}],
          balance_after=97800)  # the earlier HOLD reserved 2000
    check("E2 frozen", await n.send(n.tr(22, 4, 10)), decision="DECLINE", reason_codes=["ACCOUNT_FROZEN"], matched_rules=[], actions=[])
    check("E2 insufficient", await n.send(n.tr(22, 5, 999999, cust=C2, acct="A-2")), decision="DECLINE",
          reason_codes=["INSUFFICIENT_FUNDS"], balance_after=50000)
    # tie by id: R-0 vs R-2 both priority 20 -> R-0 first; SIM swap then transfer
    await n.send(n.ev("SIM_SWAP", 22, 6, customer=C2))
    check("E2 tie order", await n.send(n.tr(22, 7, 6000, cust=C2, acct="A-2")), matched_rules=["R-1", "R-0", "R-2", "R-3"],
          facts={"f.mins_since_sim_swap": 1})
    # txn facts on CARD_TXN: counterparty facts null; pct with avg 0
    n = Night(c, [rule("R-P", 10, "If the amount is more than 300 percent of the customer's average monthly outgoing amount and the payee is new, hold it as a dormant reactivation and keep checking the rest.")])
    await n.start()
    check("E3 card facts", await n.send(n.ev("CARD_TXN", 22, 1, customer=C2, account_id="A-2", amount=5, card_id="K",
                                            merchant={"id": "M", "category": "G", "country": "BD"}, entry_mode="POS")),
          decision="APPROVE", facts={"txn.amount_pct_of_monthly_avg": 500, "counterparty.is_new": None})


async def validation(c):
    n = Night(c, [])
    await n.start()
    base = n.tr(22, 1, 100, seq=2)
    cases = [
        ("seq as string", dict(base, seq="2"), 400, "INVALID_FIELD"),
        ("seq 0", dict(base, seq=0), 400, "INVALID_FIELD"),
        ("amount bool", dict(base, amount=True), 400, "INVALID_FIELD"),
        ("amount float", dict(base, amount=100.0), 400, "INVALID_FIELD"),
        ("amount string", dict(base, amount="100"), 400, "INVALID_FIELD"),
        ("amount negative", dict(base, amount=-5), 400, "INVALID_FIELD"),
        ("amount null", dict(base, amount=None), 400, "MISSING_FIELD"),
        ("rail lowercase", dict(base, rail="npsb"), 400, "INVALID_FIELD"),
        ("ts Z", dict(base, ts="2026-12-10T22:01:00Z"), 400, "INVALID_FIELD"),
        ("ts fractional", dict(base, ts="2026-12-10T22:01:00.5+06:00"), 400, "INVALID_FIELD"),
        ("ts bad day", dict(base, ts="2026-12-32T22:01:00+06:00"), 400, "INVALID_FIELD"),
        ("customer missing", {k: v for k, v in base.items() if k != "customer"}, 400, "MISSING_FIELD"),
        ("customer seg bad", dict(base, customer=dict(C1, segment="VIP")), 400, "INVALID_FIELD"),
        ("cp not object", dict(base, counterparty="X"), 400, "INVALID_FIELD"),
        ("first_seen bad", dict(base, counterparty={"account_id": "X", "bank": "B", "name": "N", "first_seen": "10/12/2026"}), 400, "INVALID_FIELD"),
        ("memo number", dict(base, memo=5), 400, "INVALID_FIELD"),
        ("type lowercase", dict(base, type="transfer"), 400, "UNKNOWN_TYPE"),
        ("session_id missing", {k: v for k, v in base.items() if k != "session_id"}, 400, "MISSING_FIELD"),
        ("empty body", "", 400, "MALFORMED_JSON"),
        ("null body", "null", 400, "MALFORMED_JSON"),
        ("verdict bad", n.ev("ANALYST_VERDICT", 22, 1, seq=2, ref_seq=1, verdict="MAYBE"), 400, "INVALID_FIELD"),
        ("login success string", n.ev("LOGIN", 22, 1, seq=2, customer=C1, device_id="D", geo="G", success="false"), 400, "INVALID_FIELD"),
    ]
    for name, body, st, code in cases:
        check("V " + name, await n.send(body), status=st, error=code)
    check("V valid after invalids", await n.send(base), status=200, decision="APPROVE", balance_after=99900)
    check("V dup", await n.send(base), status=200, decision="APPROVE", balance_after=99900)
    check("V dup diff received_at", await n.send(dict(base, received_at=ts(22, 1, 59))), status=200, decision="APPROVE")
    check("V mismatch", await n.send(dict(base, amount=101)), status=409, error="PAYLOAD_MISMATCH")
    # SESSION_START duplicate
    n2 = Night(c, [])
    s1 = n2.ev("SESSION_START", 22, 0, seq=1, config={"night_start": ts(22, 0), "night_end": ts(27, 0), "hold_capacity_per_hour": 1,
               "gap_timeout_ms": 1500, "accounts": n2.accounts, "rules": {"version": "V", "default": {"decision": "APPROVE", "reason": "NONE"}, "rules": []}})
    check("V start", await n2.send(s1), decision="ACK")
    check("V start dup", await n2.send(s1), decision="ACK")
    check("V end unknown session", await n2.send({"session_id": "NOPE-" + n2.sid, "seq": 2, "type": "SESSION_END", "ts": ts(22, 1), "received_at": ts(22, 1)}),
          status=400, error="UNKNOWN_SESSION")


async def sequencing(c):
    n = Night(c, [])
    await n.start()
    evs = [n.tr(22, m, 100) for m in range(1, 4)]  # seq 2,3,4
    res = await asyncio.gather(*[n.send(e) for e in reversed(evs)], n.send(evs[0]))
    bals = [r[1].get("balance_after") for r in res]
    if bals != [99700, 99800, 99900, 99900]:
        FAILS.append(f"S reverse wave balances {bals}")
    # concurrent duplicate while pending
    n2 = Night(c, [])
    await n2.start()
    e3 = n2.tr(22, 2, 100, seq=3)
    e2 = n2.tr(22, 1, 100, seq=2)
    t3a = asyncio.create_task(n2.send(e3)); t3b = asyncio.create_task(n2.send(e3))
    await asyncio.sleep(0.2)
    r2 = await n2.send(e2)
    a, b = await t3a, await t3b
    if a != b or a[1].get("balance_after") != 99800:
        FAILS.append(f"S dup-while-pending {a} {b}")
    # two missing then late
    n3 = Night(c, [])
    await n3.start()
    r5 = await n3.send(n3.tr(22, 4, 100, seq=5))
    check("S gap skip two", r5, balance_after=99900)
    check("S stale 2", await n3.send(n3.tr(22, 1, 100, seq=2)), status=409, error="STALE_SEQ")
    check("S stale 4", await n3.send(n3.tr(22, 3, 100, seq=4)), status=409, error="STALE_SEQ")
    # history excludes given-up events: out count
    # parallel nights isolation
    nights = [Night(c, []) for _ in range(5)]
    await asyncio.gather(*[x.start() for x in nights])
    rs = await asyncio.gather(*[x.send(x.tr(22, 1, 1000)) for x in nights])
    if any(r[1].get("balance_after") != 99000 for r in rs):
        FAILS.append(f"S isolation {rs}")


async def main():
    async with httpx.AsyncClient(timeout=15) as c:
        await engine(c)
        await validation(c)
        await sequencing(c)
    print(f"passed checks: {PASSES}; failures: {len(FAILS)}")
    for f in FAILS:
        print(" -", f)

asyncio.run(main())
