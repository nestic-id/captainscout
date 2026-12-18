---
title: My FPL agent rejected Haaland because a tool silently 404'd — Sentry traces showed me the 90k-token receipt
published: false
tags: devchallenge, sentrychallenge
---

*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02)*

## What I Built

**CaptainScout** is a small Fantasy Premier League agent with one job: pick next gameweek's captain. It's a plain-Python harness (no framework) running on the open-weight `qwen/qwen3.8-27b:free` model, with two tools against the public FPL API:

- `fetch_players` — the `bootstrap-static` endpoint: every player in the game
- `fetch_player_history` — one player's recent gameweeks from `element-summary`

The loop is two model calls: shortlist a captain from the player table, fetch that player's history, then confirm or reject the pick. I ship the agent in two modes — `--mode buggy` (as first written) and `--mode fixed` (what the traces told me to change) — running the exact same task so the traces can be diffed.

## Demo

74-second walkthrough of both runs (buggy receipt, silent failure, fixed
run, comparison): `evidence/demo.mp4` in the repo below.
<!-- On DEV publish: upload evidence/demo.mp4 and embed it here. -->

## Code

[github.com/nestic-id/captainscout](https://github.com/nestic-id/captainscout)
— `agent.py` is the whole agent; run both modes yourself with
`python agent.py --mode buggy` / `--mode fixed`.

## How I Traced My Agent with Sentry

A hand-rolled loop has no auto-instrumentation, so I used manual instrumentation with `sentry-sdk` 3.1.0, following Sentry's agent-tracing span conventions. One run is one tree:

```text
invoke_agent CaptainScout            gen_ai.invoke_agent
├── execute_tool fetch_players       gen_ai.execute_tool
├── chat qwen/qwen3.8-27b:free       gen_ai.chat
├── execute_tool fetch_player_history gen_ai.execute_tool
└── chat qwen/qwen3.8-27b:free       gen_ai.chat
```

Every span carries `sentry.op` plus the GenAI attributes Sentry's Agents view keys on: `gen_ai.operation.name`, `gen_ai.agent.name`, `gen_ai.tool.name`, `gen_ai.request.model`, input/output messages, tool arguments and results, and real token usage from the provider response (`gen_ai.usage.input_tokens` / `output_tokens`). I call `sentry_sdk.ai.set_conversation_id()` once per run (`captainscout-buggy-…` / `captainscout-fixed-…`), so the two modes sit side by side in **Conversations** and the comparison is a two-click diff instead of log archaeology.

Two custom attributes turned out to matter most: `app.tool.result_bytes` on every tool span, and `app.tool.silent_failure` when a tool returns an empty result without raising.

```python
with sentry_sdk.start_span(
    name=f"execute_tool {name}",
    attributes={
        "sentry.op": "gen_ai.execute_tool",
        "gen_ai.operation.name": "execute_tool",
        "gen_ai.agent.name": AGENT,
        "gen_ai.tool.name": name,
        "gen_ai.tool.call.arguments": json.dumps(args),
    },
) as span:
    result = TOOLS[name](**args, mode=mode)
    span.set_attribute("gen_ai.tool.call.result", json.dumps(result)[:4000])
    span.set_attribute("app.tool.result_bytes", len(json.dumps(result)))
    if name == "fetch_player_history" and not result:
        span.set_attribute("app.tool.silent_failure", True)
```

## What the Traces Showed

### 1. How the agent performs

Same task, same model, live FPL data, measured 18 Dec 2026:

| | buggy | fixed |
|---|---|---|
| Input tokens | **89,930** | **1,380** |
| Output tokens | 107 | 93 |
| Wall time | 15.96s | 5.81s |
| Model calls | 2 | 2 |
| Silent tool failures | 1 | 0 |
| Verdict | ❌ Reject Haaland | ✅ Confirm Haaland |

The model costs $0 on the free tier, so the bill here is quota and latency — but at any paid model's prices, the buggy run is a 65× token multiplier for an identical answer.

### 2. What went wrong

Two bugs, both invisible from the final answer alone, both obvious in the waterfall:

**Wasted tokens (the 90k receipt).** The buggy `fetch_players` returns the whole game — ~700 players, a 90,216-byte tool result — and the harness pastes that entire table into *both* model calls. The two `gen_ai.chat` spans show 44,977 and 44,957 input tokens to produce 27 and 88 output tokens. The second call only needed one player's row; it got the league.

**A broken tool call that flipped the decision.** The buggy history tool calls `/element-summary/{id}/history/` — a path that doesn't exist. It retries the 404 three times (the `execute_tool fetch_player_history` span runs 5.79s, the longest tool span in the trace), then swallows the error and returns `[]`. Green span, empty result: `app.tool.result_bytes: 2`. The model, told to say so if history is empty, dutifully rejected the best captain in the game: *"History is empty. Rejecting Captain Haaland…"* The agent didn't make a football mistake; it made a plumbing mistake and reasoned confidently on top of it.

### 3. How I fixed it

- **Filter before the model.** `fetch_players` now drops unavailable/benched players and returns the top 15 by form (2,009 bytes instead of 90,216). Turn 2 sends only the captain's row. Input tokens: 89,930 → 1,380 (−98.5%).
- **Correct endpoint, fail loud.** `/element-summary/{id}/` with no blind retry on 4xx — a wrong path now raises and lands on the span as `error.type` instead of masquerading as "no data". The history span drops to 1.52s and returns 345 real bytes.
- **Keep the tripwire.** `app.tool.silent_failure` stays in the fixed version: any future empty-but-green tool result is one attribute filter away in Sentry instead of a wrong verdict nobody can explain.

The fixed run confirms Haaland with his actual recent history in context, in well under half the wall time.

## Traces and Screenshots

![Same task, two traces](evidence/comparison.png)

![Buggy trace: two ~45k-token chat spans and the 5.79s silent-failure history span](evidence/trace-buggy.png)

![Fixed trace: filtered table, real history, Confirm Haaland](evidence/trace-fixed.png)

Conversation IDs in Sentry: `captainscout-buggy-3ba907ce` and
`captainscout-fixed-fc0eb89b` — the before/after diff in the Conversations
view is exactly the table above.
<!-- On DEV publish: upload the three PNGs (or replace with Sentry UI
     screenshots of the same conversation IDs) and embed them here. -->

## Bonus

All three, as it happens: **Conversations** (`set_conversation_id` per mode made the before/after diff trivial), a **broken tool call** (the silent 404 that rejected Haaland), and **wasted tokens** (89,930 input tokens where 1,380 sufficed). The lesson I'd keep: in an agent, the most dangerous failure isn't a red span — it's a green span with an empty result, and the most expensive line in the trace is usually the context you pasted twice.
