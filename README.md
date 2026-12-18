# CaptainScout — Sentry Agent Tracing Challenge entry

A small Fantasy Premier League captain-pick agent (plain Python, no framework)
traced with Sentry Agent Tracing manual instrumentation (`sentry-sdk` 3.1.0).
Model: `qwen/qwen3.8-27b:free` (open-weight, free tier). Tools call the public
FPL API (`bootstrap-static`, `element-summary`).

Same task, two modes:

- `--mode buggy` — as first written: full ~700-player table pasted into both
  model calls; history tool calls a non-existent path, retries 3x, swallows
  the 404 into `[]`.
- `--mode fixed` — candidates filtered before the model sees them; correct
  endpoint; 4xx fails loud.

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install sentry-sdk
.venv/bin/python agent.py --mode buggy
.venv/bin/python agent.py --mode fixed
# With a real Sentry project:
SENTRY_DSN=<your-dsn> .venv/bin/python agent.py --mode fixed
```

Without `SENTRY_DSN`, a capture transport records the span envelopes to
`evidence/spans-<mode>.json` (offline verification of the span tree).
Each run also writes `evidence/run-<mode>.json` with token/latency totals.
Model calls go through the Infron connector helper; swap `call_model` for any
OpenAI-compatible endpoint to run it elsewhere.

## Measured (18 Dec 2026, live FPL API + free model)

| | buggy | fixed |
|---|---|---|
| Input tokens | 89,934 | 1,380 |
| Output tokens | 106 | 87 |
| Wall time | 19.27s | 7.91s |
| Silent tool failures | 1 | 0 |
| Verdict | Reject Haaland (history "empty") | Confirm Haaland |

JEJAK: SUPERAGENT V10 skill_router.py → ai-builder (primary) + fault-diagnosis
(supporting), keduanya dibaca habis; konvensi span diverifikasi dari
docs.sentry.io agent tracing + halaman challenge dev.to.
