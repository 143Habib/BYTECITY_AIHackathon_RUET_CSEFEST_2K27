# Night Watch — Byte City AI Hackathon (RUET CSE Fest 2K27, Mission 01)

A real-time rule engine for the fictional Byte City Bank. The grader streams the events of
many simulated banking nights to `POST /decide`; for each event the service puts it in its
place in the night, keeps balances / holds / freezes / history, compiles the risk desk's
**spoken English rules** into exact rules, evaluates them, and answers synchronously.

- Live base URL: `https://bytecity-night-watch-bd58.onrender.com`
- Endpoints: `GET /health` → `{"status":"ok"}` · `POST /decide` → one decision per event · `GET /` → a short JSON description

## Run locally

```bash
python -m pip install -r requirements.txt          # Python 3.12
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

Exactly **one worker process**: a night's state lives in that process's memory.

Tests and replay:

```bash
python -m pytest tests -q                              # ~440 unit, end-to-end and fuzz tests
python -m tests.replay fixtures/night0.json             # replay a night in-process
python -m tests.replay fixtures/night0.json https://bytecity-night-watch-bd58.onrender.com
```

`fixtures/night0.json` is the official practice night (Night_Watch_Night_0.json from the
problem ZIP); it is not committed — copy it there to run the replay.

### Environment variables (all optional)

| Variable | Meaning |
| --- | --- |
| `ANTHROPIC_API_KEY` | Enables the LLM fallback for rule texts the deterministic compiler cannot fully read |
| `NW_LLM_MODEL` | Model for the fallback, default `claude-opus-5-5` |
| `NW_LLM_TIMEOUT` / `NW_LLM_EFFORT` | Fallback timeout in seconds (default 4) and effort (default `low`) |
| `NW_KEEPALIVE_URL` / `NW_KEEPALIVE` | Self `/health` ping so a free instance never sleeps (uses `RENDER_EXTERNAL_URL` on Render; `NW_KEEPALIVE=0` disables) |

## Deployment

Render web service (Singapore), Python 3.12.8, build `pip install -r requirements.txt`, start
`uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`. `render.yaml`, `Dockerfile`
and `Procfile` are included for other hosts. HTTPS is terminated by the platform.

## Architecture

```
app/main.py        HTTP layer, raw-body JSON parsing, contract error bodies
app/validation.py  strict per-type validation and typed projection (unknown fields dropped)
app/session.py     per-night sequencer: reorder by seq, duplicates, gap timeout, STALE_SEQ
app/engine.py      ledger + decision pipeline, hold capacity, freeze, analyst verdicts
app/features.py    the 49 feature keys and 8 built-in facts of the keyword table
app/compiler.py    deterministic English -> rule compiler
app/llm.py         optional, validated Claude fallback for unreadable rule texts
app/evaluator.py   condition evaluation with the strict missing/type semantics
tests/             compiler paraphrases, engine end-to-end tests, replay harness
```

**Ordering.** Each night has an asyncio lock and a single drain loop that applies events in
`seq` order; HTTP handlers only await a shared Future, so a duplicate that arrives while its
first copy is still buffered gets the same answer. When a higher seq is buffered, the missing
slots are given up `gap_timeout_ms` after the earliest buffered arrival (a monotonic deadline
that later arrivals do not extend); a given-up seq later answers `409 STALE_SEQ`. A completed
seq with a different payload answers `409 PAYLOAD_MISMATCH`. The duplicate fingerprint is the
projected event without `received_at`. Invalid events (400) change nothing and do not take
their seq's turn; a 422 does. Nights never block one another.

**Ledger.** One synchronous step per event commits the money effect, the history entry and the
stored response, so a burst of concurrent requests for one account can never double-spend.
Pipeline (Problem Statement §10.2): incoming credit → frozen → funds → rules → hourly hold
capacity (Dhaka clock hour, never reclaimed) → freeze → apply and store. HOLD reserves; FRAUD
releases an open hold, LEGIT captures it and credits an INTERNAL receiver; a FRAUD verdict on
any processed TRANSFER marks its payee as confirmed fraud.

**Rules.** Enabled rules run in `(priority, id)` order; a matching stop rule ends evaluation.
Facts of every enabled rule are computed first (memoised), so short-circuiting never hides a
graded fact; `event.*` and names outside the keyword table are never echoed. When several rules
match, the decision is the most severe (DECLINE > HOLD > APPROVE) and `reason_codes` are the
matched rules' reasons in evaluation order, de-duplicated, `NONE` dropped (`["NONE"]` if empty).
FREEZE fires when the final decision is DECLINE and a matched DECLINE rule says freeze.

**Compiler.** Quoted literals are extracted verbatim; the outcome (decision, reason, freeze,
stop) is read from the fixed outcome words; the condition span is cut out (condition-first,
outcome-first or outcome-in-the-middle); phrases that contain and/or/commas ("or less",
"is missing or null", value lists, event-kind lists, parentheticals, "including this one")
are protected; a recursive-descent parser handles both/either/all of these/any one of these/
it is not the case that; each leaf is mapped to a keyword by its meaning (event kinds, key
entity, window, measure, filter, current-event inclusion) plus a typed operator and value.
A phrase naming something the table does not define compiles to a fact that is always missing.
An unreadable rule never sinks the ruleset: it is dropped (never matches) and the night gets
an ACK. With `ANTHROPIC_API_KEY` set, a rule whose parse failed or left an unknown phrase is
sent once to Claude with the keyword table; the JSON is accepted only if every fact, operator,
number, window and literal checks out against the table and the text.

Safety rules in the compiler: a numeric comparison never lands on a boolean/enum fact (the
phrase is split instead: "a card payment made online for at least 5000 Taka"); a "not" the
parser cannot place fails the rule rather than compiling the positive; a past event's memo,
method or device is never read as the current event's field; a value list stops at a clause
boundary. An event kind said in the condition ("it's an MFS cash-out of more than 20000 Taka",
"For any transfer where ...") is kept unless the rest of the condition only exists on that kind
(Night 0's "a transfer to a payee they have never paid before" stays `counterparty.is_new`).

Testing the compiler: ~250 paraphrase cases written to the desk conventions of Rule Language
§1.7 (every keyword-table Meaning, enums in plain words, types, empty lists, nesting, every
outcome/stop wording), plus a fuzz test that composes 186 proven single conditions with
both/either/not/lists and six outcome placements and checks the exact AST.

## Assumptions (where the documents leave room)

- Several matching rules with different decisions: most severe wins (see above).
- `received_at` earlier than `ts` is an impossible value → `400 INVALID_FIELD`.
- Timestamps must be exactly `YYYY-MM-DDTHH:MM:SS+06:00`.
- Consecutive missing seqs are given up together at one deadline.
- An MFS cash-out has no `device_id` (extra fields are ignored), so it never counts for device keys.

## Tech stack and credits

Python 3.12, FastAPI 0.111, Uvicorn 0.30, httpx 0.27, pytest 8.2, Anthropic Python SDK 2.19
(optional fallback, model `claude-opus-5-5`). Hosting: Render.

**AI tools used:** Claude Code (Anthropic, model Claude Opus 5.5) as the AI coding assistant
during the build window; Claude Opus 5.5 via the Anthropic API as the optional runtime
fallback for compiling rule texts.
