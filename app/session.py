"""Per-night sequencing: ordering, duplicates, gaps (Problem Statement §6, §8.4).

One asyncio event loop, one process. Each night has its own lock and its own
state, so nights never block each other. Events are applied strictly in seq order
by a single drain loop per night; HTTP handlers only wait on a Future.

Gap policy: when a higher seq is buffered while next_seq is missing, the missing
slots are given up gap_timeout_ms after the earliest arrival among the buffered
events (a later arrival does not extend the wait). Given-up seqs answer STALE_SEQ.
"""
from __future__ import annotations

import asyncio
import json
import time

from .compiler import compile_ruleset
from .engine import Night

WAIT_LIMIT_S = 7.5


def fingerprint(ev: dict) -> str:
    """Identity of a delivery: projected known fields, received_at excluded."""
    return json.dumps({k: v for k, v in ev.items() if k != "_ts"}, sort_keys=True,
                      separators=(",", ":"), ensure_ascii=False)


class Pending:
    __slots__ = ("ev", "fp", "future", "arrived")

    def __init__(self, ev, fp, future):
        self.ev = ev
        self.fp = fp
        self.future = future
        self.arrived = time.monotonic()


class SessionRunner:
    def __init__(self, session_id: str, first_seq: int):
        self.night = Night(session_id)
        self.next_seq = first_seq
        self.pending: dict[int, Pending] = {}
        self.done: dict[int, tuple] = {}       # seq -> (fp, status, body)
        self.skipped: set[int] = set()
        self.lock = asyncio.Lock()
        self.gap_task: asyncio.Task | None = None
        self.gap_deadline: float | None = None
        self.last_touch = time.monotonic()

    # -------------------------------------------------------------- arrival
    async def submit(self, ev: dict):
        self.last_touch = time.monotonic()
        seq = ev["seq"]
        fp = fingerprint(ev)
        if seq in self.done:
            dfp, status, body = self.done[seq]
            if dfp != fp:
                return 409, {"error": "PAYLOAD_MISMATCH"}
            return status, body
        if seq in self.skipped or seq < self.next_seq:
            return 409, {"error": "STALE_SEQ"}
        p = self.pending.get(seq)
        if p is not None:
            if p.fp != fp:
                return 409, {"error": "PAYLOAD_MISMATCH"}
            fut = p.future
        else:
            fut = asyncio.get_running_loop().create_future()
            self.pending[seq] = Pending(ev, fp, fut)
            asyncio.ensure_future(self.drain())
        try:
            return await asyncio.wait_for(asyncio.shield(fut), WAIT_LIMIT_S)
        except asyncio.TimeoutError:
            return 503, {"error": "TIMEOUT"}

    # -------------------------------------------------------------- processing
    async def drain(self):
        async with self.lock:
            while self.next_seq in self.pending:
                p = self.pending.pop(self.next_seq)
                status, body = await self._process(p.ev)
                self.done[p.ev["seq"]] = (p.fp, status, body)
                if not p.future.done():
                    p.future.set_result((status, body))
                self.next_seq += 1
            self._arm_gap()

    async def _process(self, ev):
        t = ev["type"]
        try:
            if t in ("SESSION_START", "RULES_UPDATE"):
                rs = ev["config"]["rules"] if t == "SESSION_START" else ev["rules"]
                compiled, ok = await compile_ruleset(rs)
                return self.night.apply(ev, compiled, compile_failed=not ok)
            return self.night.apply(ev)
        except Exception as exc:  # never let one event kill the night
            import traceback
            traceback.print_exc()
            return 500, {"error": "INTERNAL", "detail": str(exc)[:200]}

    def _arm_gap(self):
        if not self.pending:
            if self.gap_task:
                self.gap_task.cancel()
            self.gap_task = None
            self.gap_deadline = None
            return
        earliest = min(p.arrived for p in self.pending.values())
        deadline = earliest + self.night.gap_timeout_ms / 1000.0
        if self.gap_task and not self.gap_task.done() and self.gap_deadline == deadline:
            return
        if self.gap_task:
            self.gap_task.cancel()
        self.gap_deadline = deadline
        self.gap_task = asyncio.ensure_future(self._gap_wait(deadline))

    async def _gap_wait(self, deadline):
        delay = deadline - time.monotonic()
        if delay > 0:
            await asyncio.sleep(delay)
        async with self.lock:
            if self.gap_deadline != deadline or not self.pending:
                return
            if self.next_seq in self.pending:
                pass
            else:
                first = min(self.pending)
                for s in range(self.next_seq, first):
                    self.skipped.add(s)
                self.next_seq = first
            self.gap_task = None
            self.gap_deadline = None
        await self.drain()


class Registry:
    def __init__(self):
        self.sessions: dict[str, SessionRunner] = {}

    def get(self, sid):
        return self.sessions.get(sid)

    def create(self, sid, first_seq):
        r = SessionRunner(sid, first_seq)
        self.sessions[sid] = r
        return r


REGISTRY = Registry()
