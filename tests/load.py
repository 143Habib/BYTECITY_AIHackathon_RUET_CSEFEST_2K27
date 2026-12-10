"""Load / timing smoke test against a deployed service.

    python -m tests.load https://bytecity-night-watch-bd58.onrender.com

Runs several nights at once, each with a 30-request burst on one account sent in random
order, plus a dropped seq (gap timeout) and a late copy (STALE_SEQ). Prints latencies.
"""
import asyncio
import json
import random
import statistics
import sys
import time
import uuid

import httpx

sys.path.insert(0, ".")
from tests.test_engine import start_event, transfer  # noqa: E402


async def night(c, lat, rules):
    sid = "LOAD-" + uuid.uuid4().hex[:8]
    t = time.perf_counter()
    r = await c.post("/decide", content=json.dumps(start_event(sid, rules=rules,
                     accounts=[{"account_id": "A-1", "customer_id": "C-1", "balance": 20000}])))
    lat.append(time.perf_counter() - t)
    assert r.status_code == 200, r.text
    evs = [transfer(sid, i + 2, 1 + i, 1000) for i in range(30)]
    random.shuffle(evs)

    async def send(ev):
        t0 = time.perf_counter()
        rr = await c.post("/decide", content=json.dumps(ev))
        lat.append(time.perf_counter() - t0)
        return ev["seq"], rr.status_code, rr.json()
    res = sorted(await asyncio.gather(*(send(e) for e in evs)))
    approved = sum(1 for _, s, b in res if b.get("decision") == "APPROVE")
    assert approved == 20 and res[-1][2]["balance_after"] == 0, (approved, res[-1])
    # gap: seq 33 missing, 34 must wait about 1.5 s then go
    t0 = time.perf_counter()
    rr = await c.post("/decide", content=json.dumps(transfer(sid, 34, 40, 1)))
    gap = time.perf_counter() - t0
    late = await c.post("/decide", content=json.dumps(transfer(sid, 32, 39, 1)))
    stale = await c.post("/decide", content=json.dumps(transfer(sid, 33, 39, 1)))
    return gap, rr.status_code, late.status_code, stale.json()


async def main(base):
    rules = [{"id": "R-1", "priority": 10, "enabled": True,
              "text": "If the account has already sent 25 or more outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 30 minutes before this one, hold it as mule activity and keep checking the rest."}]
    lat = []
    async with httpx.AsyncClient(base_url=base, timeout=15) as c:
        await c.get("/health")
        out = await asyncio.gather(*(night(c, lat, rules) for _ in range(4)))
    for gap, s34, s32, s33 in out:
        print(f"gap wait {gap:.2f}s status {s34}; seq32 {s32}; late seq33 -> {s33}")
    lat.sort()
    print(f"{len(lat)} requests: median {statistics.median(lat) * 1000:.0f} ms, "
          f"p95 {lat[int(len(lat) * 0.95)] * 1000:.0f} ms, max {lat[-1] * 1000:.0f} ms")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
