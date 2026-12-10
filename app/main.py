"""HTTP layer: GET /health, POST /decide (Problem Statement §5, §8)."""
from __future__ import annotations

import json

from fastapi import FastAPI, Request
from fastapi.responses import Response

from .session import REGISTRY
from .validation import Invalid, validate_accounts, validate_shape

app = FastAPI(title="Night Watch")


def _json(status: int, body: dict) -> Response:
    return Response(content=json.dumps(body, ensure_ascii=False, separators=(",", ":")),
                    status_code=status, media_type="application/json")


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
