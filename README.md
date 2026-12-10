# Night Watch

**A stateful fraud decision API for the fictional Byte City Bank.**

Byte City AI Hackathon · RUET CSE Fest 2K27 · Mission 01

Night Watch turns the risk desk’s English rules into executable conditions. It processes events in sequence and returns an `APPROVE`, `HOLD`, `DECLINE`, or `ACK` response with the matching rules, reason codes, and relevant facts.

[Live API](https://bytecity-night-watch-bd58.onrender.com/) · [Health check](https://bytecity-night-watch-bd58.onrender.com/health) · [Try it in your browser](#try-it-in-your-browser) · [Run locally](#run-locally)

## API

Use `https://bytecity-night-watch-bd58.onrender.com` as the grader’s base URL.

| Method and path | Response |
| --- | --- |
| `GET /` | Service description and available endpoints |
| `GET /health` | `200` with `{"status":"ok"}` |
| `POST /decide` | Accepts one JSON event and returns the corresponding decision or contract error |

### Try it in your browser

1. Open the [live API](https://bytecity-night-watch-bd58.onrender.com/) in Chrome or Edge.
2. On that tab, open the Developer Tools Console with **Ctrl+Shift+J** on Windows or **Option+Command+J** on macOS.
3. Review and run the script below. It creates a fresh simulated session on every run. Look for `SESSION_START 200` with `ACK`, then `TRANSFER 200` with `HOLD` and `balance_after: 65000`.

<details>
<summary>Show the browser demo script</summary>

```javascript
(async () => {
  const session_id = `browser-${crypto.randomUUID()}`;
  const account_id = 'A-DEMO';
  const customer_id = 'C-DEMO';
  const send = async (event) => {
    const response = await fetch('/decide', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id, ...event }),
    });
    const body = await response.json();
    console.log(event.type, response.status, body);
    if (!response.ok) throw new Error(`${event.type} failed: ${response.status}`);
    return body;
  };

  const start = await send({
    type: 'SESSION_START', seq: 1,
    ts: '2026-12-10T22:30:00+06:00', received_at: '2026-12-10T22:30:00+06:00',
    config: {
      night_start: '2026-12-10T22:30:00+06:00', night_end: '2026-12-11T04:00:00+06:00',
      hold_capacity_per_hour: 5, gap_timeout_ms: 1500,
      accounts: [{ account_id, customer_id, balance: 80000 }],
      rules: {
        version: 'DEMO-1', default: { decision: 'APPROVE', reason: 'NONE' },
        rules: [{
          id: 'R-DEMO-HOLD', priority: 10, enabled: true,
          text: 'If the amount is at least 10000 Taka, hold it as mule activity and keep checking the rest.',
        }],
      },
    },
  });
  if (start.decision !== 'ACK') throw new Error('Expected ACK');

  const transfer = await send({
    type: 'TRANSFER', seq: 2, account_id, amount: 15000,
    ts: '2026-12-10T22:31:00+06:00', received_at: '2026-12-10T22:31:00+06:00',
    rail: 'NPSB', device_id: 'D-DEMO', geo: 'Dhaka',
    customer: {
      id: customer_id, segment: 'SALARIED', age_band: '26-35', avg_monthly_out: 30000,
      home_geo: 'Dhaka', account_age_days: 1460, last_active_days: 1,
    },
    counterparty: {
      account_id: 'X-DEMO', bank: 'Demo Bank', name: 'Demo Traders', first_seen: null,
    },
  });
  if (transfer.decision !== 'HOLD' || transfer.balance_after !== 65000) {
    throw new Error('Expected HOLD with 65,000 BDT available');
  }
  console.info('Night Watch demo passed');
})();
```

</details>

The demo seeds an account with 80,000 BDT and asks the engine to hold a simulated 15,000 BDT transfer. The hold reserves funds, leaving 65,000 BDT available. Opening `/decide` directly in the address bar sends a `GET` request and returns `405 Method Not Allowed`.

## How it works

```mermaid
flowchart TD
    Event["Incoming event"] --> Validate["Validate the event"]
    Validate --> Sequence["Order events by session and sequence number"]
    Sequence --> Apply["Evaluate and apply the event"]
    Rules["Risk desk rule text"] --> Compiler["Compile conditions"]
    Compiler --> Apply
    Apply --> Result["Store and return the response"]
```

| Component | Responsibility |
| --- | --- |
| [HTTP and validation](app/main.py) | Parses request bodies and applies the event schema in [`validation.py`](app/validation.py). Unknown input fields are dropped before evaluation. |
| [Session sequencer](app/session.py) | Buffers out-of-order events per night. A duplicate with the same projected payload replays the prior result. A conflicting payload returns `409 PAYLOAD_MISMATCH`, and a skipped sequence arriving after the gap deadline returns `409 STALE_SEQ`. |
| [Rule compiler](app/compiler.py) | Maps English conditions to typed operators, facts, thresholds, and logical groups. An [optional Claude fallback](app/llm.py) handles unresolved text and validates its output before use. |
| [Facts and evaluator](app/features.py) | Implements 49 feature keys and 8 built-in facts. The [evaluator](app/evaluator.py) checks the rules in priority and ID order and supports stopping at a matching rule. |
| [Ledger and decisions](app/engine.py) | Tracks available balances, holds, freezes, analyst verdicts, and hourly hold capacity. A hold reserves funds. A `FRAUD` verdict releases an open hold, and a `LEGIT` verdict captures it. |

The engine checks account freezes and available funds before evaluating payment rules. It applies hold capacity and any resulting freeze before recording the outcome. Per-session serialization lets independent nights progress concurrently while each night applies one ledger update at a time.

## Run locally

Use Python 3.12 and one Uvicorn worker. Session state lives in the worker’s memory.

```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

```bash
curl http://localhost:8000/health
python -m pytest tests -q
```

### Replay the official practice night

Save `Night_Watch_Night_0.json` from the organizer’s problem ZIP as `fixtures/night0.json`. The replay harness checks the expected status and decision fields and sends the out-of-order wave concurrently.

```bash
python -m tests.replay fixtures/night0.json
python -m tests.replay fixtures/night0.json https://bytecity-night-watch-bd58.onrender.com
```

The test suite also exercises rule paraphrases, combinations of logical operators, ledger effects, duplicate handling, and session isolation.

## Deployment

The grader URL points to the Render service. Use `GET /health` for the health check and one instance with one worker to keep all events for a night in the same process. A process restart clears active session state.

| Setting | Value |
| --- | --- |
| Runtime | Python 3.12.8 |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1` |
| Health check | `/health` |

The repository includes [`render.yaml`](render.yaml), a [`Dockerfile`](Dockerfile), and a [`Procfile`](Procfile).

<details>
<summary>Optional environment variables</summary>

| Variable | Purpose |
| --- | --- |
| `ANTHROPIC_API_KEY` | Enables the Claude fallback for unresolved rule text. |
| `NW_LLM_MODEL` | Fallback model. Defaults to `claude-opus-5-5`. |
| `NW_LLM_TIMEOUT` / `NW_LLM_EFFORT` | Defaults to four seconds and `low` effort. |
| `NW_KEEPALIVE_URL` / `NW_KEEPALIVE` | Configures the periodic health ping. Uses `RENDER_EXTERNAL_URL` when available. Set `NW_KEEPALIVE=0` to disable it. |

</details>

## Behavior notes

- If multiple matching rules give different outcomes, the most severe decision wins: `DECLINE`, then `HOLD`, then `APPROVE`.
- Rule windows use event time. Hold capacity uses the Dhaka clock hour, and resolving a hold does not restore capacity for that hour.
- Timestamps use `YYYY-MM-DDTHH:MM:SS+06:00`. The service rejects deliveries where `received_at` precedes `ts`.
- When one rule remains unreadable, the compiler can skip that rule and acknowledge the ruleset. The ruleset-level `422 COMPILATION_FAILED` response preserves the previous active rules after a failed update.

## Credits

Built with Python, FastAPI, Uvicorn, HTTPX, and pytest for Byte City AI Hackathon at RUET CSE Fest 2K27. The team used Claude Code with Claude Opus 5.5 during development. Claude Opus 5.5 is also the optional runtime compiler fallback.
