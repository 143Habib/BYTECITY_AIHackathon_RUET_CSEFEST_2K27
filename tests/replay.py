"""Replay a night file against the service and compare every response.

    python -m tests.replay fixtures/night0.json                 # in-process
    python -m tests.replay fixtures/night0.json https://host    # deployed service

Deliveries are sent in file order. Consecutive deliveries of an "ooo" wave block are
sent concurrently with a small stagger, like the grader. A fresh session_id is used
per run so the same file can be replayed against a live service many times.
"""
from __future__ import annotations

import asyncio
import json
import sys
import uuid

import httpx

IGNORED = {"explanation"}


def compare(expected_status, expected_body, status, body):
    errs = []
    if status != expected_status:
        errs.append(f"status {status} != {expected_status}")
    if not isinstance(body, dict):
        return errs + ["body not an object"]
    for k, v in expected_body.items():
        if k in IGNORED:
            continue
        if k == "facts":
            got = body.get("facts") or {}
            for fk, fv in v.items():
                if fk not in got or got[fk] != fv or type(got[fk]) is not type(fv):
                    errs.append(f"facts.{fk}: {got.get(fk, '<absent>')!r} != {fv!r}")
            continue
        if body.get(k) != v:
            errs.append(f"{k}: {body.get(k)!r} != {v!r}")
    return errs


async def replay(path: str, base: str | None = None, stagger: float = 0.05, verbose=True):
    night = json.load(open(path, encoding="utf-8"))
    sid = f"{night.get('night', 'N')}-{uuid.uuid4().hex[:8]}"
    if base:
        client = httpx.AsyncClient(base_url=base, timeout=10)
    else:
        from app.main import app
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", timeout=10)
    failures = 0
    async with client:
        deliveries = night["deliveries"]
        i = 0
        while i < len(deliveries):
            group = [deliveries[i]]
            if deliveries[i].get("wave") not in (None, "seq"):
                blk = deliveries[i].get("block")
                j = i + 1
                while j < len(deliveries) and deliveries[j].get("wave") == deliveries[i]["wave"] \
                        and deliveries[j].get("block") == blk:
                    group.append(deliveries[j])
                    j += 1
            # the order inside an ooo wave comes from night["waves"]
            for w in night.get("waves", []):
                order = w.get("order")
                if order and sorted(order) == sorted(d["event"]["seq"] for d in group) and len(group) > 1:
                    group.sort(key=lambda d: order.index(d["event"]["seq"]))

            async def send(d, delay):
                await asyncio.sleep(delay)
                ev = dict(d["event"])
                if "session_id" in ev:
                    ev["session_id"] = sid
                content = json.dumps(ev) if "raw" not in d else d["raw"]
                r = await client.post("/decide", content=content, headers={"content-type": "application/json"})
                try:
                    body = r.json()
                except Exception:
                    body = r.text
                return d, r.status_code, body

            results = await asyncio.gather(*(send(d, k * stagger) for k, d in enumerate(group)))
            for d, status, body in results:
                errs = compare(d["status"], d["body"], status, body)
                seq = d["event"].get("seq")
                if errs:
                    failures += 1
                    print(f"  FAIL seq {seq}: {'; '.join(errs)}")
                elif verbose:
                    print(f"  ok   seq {seq} -> {status} {body.get('decision', body.get('error'))}")
            i += len(group)
    print(f"{path}: {len(night['deliveries']) - failures}/{len(night['deliveries'])} deliveries match")
    return failures


if __name__ == "__main__":
    base = sys.argv[2] if len(sys.argv) > 2 else None
    sys.exit(1 if asyncio.run(replay(sys.argv[1], base)) else 0)
