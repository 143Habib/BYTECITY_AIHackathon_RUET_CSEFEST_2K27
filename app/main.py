"""HTTP layer: GET /health, POST /decide (Problem Statement §5, §8)."""
from __future__ import annotations

import json
import os

from fastapi import FastAPI, Request
from fastapi.responses import Response

from .session import REGISTRY
from .validation import Invalid, validate_accounts, validate_shape

app = FastAPI(title="Night Watch")


async def _keepalive(url: str):
    """Free hosting sleeps after ~15 idle minutes and loses in-memory state; a
    periodic request to our own public /health keeps the single instance awake."""
    import asyncio

    import httpx
    every = int(os.environ.get("NW_KEEPALIVE_SECONDS", "240"))
    print(f"[keepalive] pinging {url.rstrip('/')}/health every {every}s", flush=True)
    n = 0
    async with httpx.AsyncClient(timeout=10) as c:
        while True:
            await asyncio.sleep(every)
            n += 1
            try:
                r = await c.get(url.rstrip("/") + "/health")
                if r.status_code != 200 or n % 15 == 1:   # first ping, then about hourly
                    print(f"[keepalive] ping {n}: {r.status_code}", flush=True)
            except Exception as exc:
                print(f"[keepalive] ping {n} failed: {exc!r}", flush=True)


@app.on_event("startup")
async def _startup():
    import asyncio
    url = os.environ.get("NW_KEEPALIVE_URL") or os.environ.get("RENDER_EXTERNAL_URL")
    if url and os.environ.get("NW_KEEPALIVE", "1") != "0":
        asyncio.get_running_loop().create_task(_keepalive(url))


def _json(status: int, body: dict) -> Response:
    return Response(content=json.dumps(body, ensure_ascii=False, separators=(",", ":")),
                    status_code=status, media_type="application/json")


@app.get("/")
async def root():
    return _json(200, {"service": "Night Watch fraud rule engine", "status": "ok",
                       "endpoints": {"GET /health": "liveness", "POST /decide": "one event in, one decision out"}})


_DEMO = os.path.join(os.path.dirname(__file__), "demo.html")


@app.get("/demo")
async def demo():
    """A browser page that plays sample nights against POST /decide on this server."""
    with open(_DEMO, "rb") as f:
        return Response(f.read(), media_type="text/html; charset=utf-8")


@app.get("/health")
async def health():
    return _json(200, {"status": "ok"})


@app.post("/decide")
async def decide(request: Request):
    raw = await request.body()
    try:
        data = json.loads(raw)
    except Exception:
        return _json(400, {"error": "MALFORMED_JSON"})
    if not isinstance(data, dict):
        return _json(400, {"error": "MALFORMED_JSON"})
    try:
        ev = validate_shape(data)
    except Invalid as e:
        return _json(400, {"error": e.code})
    runner = REGISTRY.get(ev["session_id"])
    if ev["type"] == "SESSION_START":
        if runner is None:
            runner = REGISTRY.create(ev["session_id"], ev["seq"])
            runner.accounts = {a["account_id"] for a in ev["config"]["accounts"]}
    else:
        if runner is None:
            return _json(400, {"error": "UNKNOWN_SESSION"})
        try:
            validate_accounts(ev, runner.accounts)
        except Invalid as e:
            return _json(400, {"error": e.code})
    status, body = await runner.submit(ev)
    return _json(status, body)
