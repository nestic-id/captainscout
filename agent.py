#!/usr/bin/env python3
"""CaptainScout: a small FPL captain-pick agent, traced with Sentry Agent Tracing.

Two modes, same task ("pick a Fantasy Premier League captain for next gameweek"):
  --mode buggy   the version as first written: a tool that silently 404s and
                 retries, and the full 700-player table pasted into every
                 model call.
  --mode fixed   what the traces told us to change: correct endpoint, fail
                 loud on 4xx, filter candidates before the model sees them.

Model: qwen/qwen3.8-27b:free via the Infron connector helper (free tier).
Tracing: sentry-sdk 3.x manual instrumentation. With SENTRY_DSN set, spans go
to Sentry; without it, a capture transport records envelopes to
evidence/spans-<mode>.json so the span tree can be verified offline.
"""
import argparse, json, os, subprocess, sys, time, urllib.request, urllib.error, uuid

import sentry_sdk
import sentry_sdk.ai
from sentry_sdk.transport import Transport

AGENT = "CaptainScout"
MODEL = "qwen/qwen3.8-27b:free"
FPL = "https://fantasy.premierleague.com/api"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
INFON_CLIENT = os.path.expanduser("~/workspace/custom-connectors/custom.infron/bin/client.py")
HERE = os.path.dirname(os.path.abspath(__file__))


class CaptureTransport(Transport):
    """Offline transport: records every envelope item instead of sending it."""
    def __init__(self, options=None):
        super().__init__(options)
        self.items = []

    def capture_envelope(self, envelope):
        for item in envelope.items:
            try:
                self.items.append({"type": item.type, "payload": item.payload.json})
            except Exception:
                self.items.append({"type": item.type, "payload": None})

    def flush(self, timeout, callback=None):
        pass

    def kill(self):
        pass


def init_sentry(mode):
    dsn = os.environ.get("SENTRY_DSN")
    transport = None if dsn else CaptureTransport()
    sentry_sdk.init(
        dsn=dsn or "https://public@o0.ingest.sentry.io/0",
        transport=transport,
        traces_sample_rate=1.0,
        default_integrations=False,
        environment=mode,
        data_collection={"gen_ai": {"inputs": True, "outputs": True}},
    )
    return transport


def http_get_json(url, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


# ---------------------------------------------------------------- tools
def tool_fetch_players(mode):
    """bootstrap-static: every player in the game."""
    data = http_get_json(f"{FPL}/bootstrap-static/")
    teams = {t["id"]: t["short_name"] for t in data["teams"]}
    players = [{
        "id": e["id"], "name": e["web_name"], "team": teams.get(e["team"]),
        "form": float(e["form"]), "points": e["total_points"],
        "cost": e["now_cost"] / 10, "minutes": e["minutes"],
        "status": e["status"], "chance": e["chance_of_playing_next_round"],
    } for e in data["elements"]]
    if mode == "fixed":
        # Filter BEFORE the model sees the table: available, playing, in form.
        players = [p for p in players if p["status"] == "a" and p["minutes"] > 600]
        players.sort(key=lambda p: p["form"], reverse=True)
        players = players[:15]
    return players


def tool_fetch_player_history(player_id, mode):
    """Recent gameweek history for one player.

    Buggy mode calls a path that does not exist (/history/ suffix), retries it
    three times, and swallows the 404 into an empty list — the agent then
    reasons as if the player simply has no history.
    """
    if mode == "buggy":
        url = f"{FPL}/element-summary/{player_id}/history/"
        for attempt in range(3):
            try:
                return http_get_json(url)["history"][-5:]
            except urllib.error.HTTPError:
                time.sleep(1)  # blind retry, even on 404
        return []  # silent failure: looks like "no data"
    data = http_get_json(f"{FPL}/element-summary/{player_id}/")
    return [{"round": h["round"], "points": h["total_points"],
             "minutes": h["minutes"], "goals": h["goals_scored"],
             "assists": h["assists"]} for h in data["history"][-5:]]


TOOLS = {"fetch_players": tool_fetch_players,
         "fetch_player_history": tool_fetch_player_history}


def run_tool(name, args, mode):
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
        try:
            result = TOOLS[name](**args, mode=mode)
        except Exception as exc:
            span.set_attribute("error.type", type(exc).__name__)
            span.set_attribute("sentry.status.message", str(exc)[:200])
            raise
        text = json.dumps(result)
        span.set_attribute("gen_ai.tool.call.result", text[:4000])
        span.set_attribute("app.tool.result_bytes", len(text))
        if name == "fetch_player_history" and not result:
            # The buggy path lands here: green span, empty result.
            span.set_attribute("app.tool.silent_failure", True)
        return result


# ---------------------------------------------------------------- model
def call_model(prompt, max_tokens=300):
    with sentry_sdk.start_span(
        name=f"chat {MODEL}",
        attributes={
            "sentry.op": "gen_ai.chat",
            "gen_ai.operation.name": "chat",
            "gen_ai.provider.name": "infron",
            "gen_ai.request.model": MODEL,
            "gen_ai.agent.name": AGENT,
            "gen_ai.input.messages": json.dumps(
                [{"role": "user", "parts": [{"type": "text", "content": prompt[:8000]}]}]),
            "app.prompt_chars": len(prompt),
        },
    ) as span:
        prompt_file = os.path.join(HERE, "evidence", ".prompt.txt")
        with open(prompt_file, "w") as f:
            f.write(prompt)
        out = subprocess.run(
            [sys.executable, INFON_CLIENT, "chat", "--model", MODEL,
             "--prompt-file", prompt_file, "--max-tokens", str(max_tokens)],
            capture_output=True, text=True, timeout=180)
        if out.returncode != 0:
            span.set_attribute("error.type", "ModelCallFailed")
            raise RuntimeError(f"model call failed: {out.stderr[:300]}")
        result = json.loads(out.stdout)["result"]
        usage = result["usage"]
        text = result["choices"][0]["message"]["content"]
        span.set_attributes({
            "gen_ai.response.model": result.get("model", MODEL),
            "gen_ai.usage.input_tokens": usage["prompt_tokens"],
            "gen_ai.usage.output_tokens": usage["completion_tokens"],
            "gen_ai.output.messages": json.dumps(
                [{"role": "assistant", "parts": [{"type": "text", "content": text}]}]),
        })
        return text, usage


# ---------------------------------------------------------------- agent
def run_agent(mode):
    conversation_id = f"captainscout-{mode}-{uuid.uuid4().hex[:8]}"
    sentry_sdk.ai.set_conversation_id(conversation_id)
    stats = {"mode": mode, "conversation_id": conversation_id,
             "input_tokens": 0, "output_tokens": 0, "model_calls": 0,
             "tool_calls": 0, "tool_errors": 0, "silent_failures": 0}
    t0 = time.time()
    with sentry_sdk.start_span(
        name=f"invoke_agent {AGENT}",
        attributes={
            "sentry.op": "gen_ai.invoke_agent",
            "gen_ai.operation.name": "invoke_agent",
            "gen_ai.agent.name": AGENT,
            "gen_ai.conversation.id": conversation_id,
            "app.mode": mode,
        },
    ) as agent_span:
        players = run_tool("fetch_players", {}, mode)
        stats["tool_calls"] += 1

        # Turn 1: shortlist. Buggy mode pastes the whole player table.
        table = json.dumps(players)
        shortlist, usage = call_model(
            "You are an FPL analyst. From this player table (JSON), name the "
            "single best captain pick for next gameweek and the runner-up. "
            "Reply with exactly two lines: 'CAPTAIN: <name> (id <id>)' and "
            f"'VICE: <name> (id <id>)'.\n\n{table}")
        stats["model_calls"] += 1
        stats["input_tokens"] += usage["prompt_tokens"]
        stats["output_tokens"] += usage["completion_tokens"]

        captain_id = None
        for line in shortlist.splitlines():
            if line.strip().upper().startswith("CAPTAIN") and "id" in line:
                captain_id = int("".join(c for c in line.split("id")[-1] if c.isdigit()))
        if captain_id is None:  # fall back to top-form player so the run completes
            captain_id = max(players, key=lambda p: p["form"])["id"]

        history = run_tool("fetch_player_history", {"player_id": captain_id}, mode)
        stats["tool_calls"] += 1
        if not history:
            stats["silent_failures"] += 1

        # Turn 2: final call. Buggy mode resends the whole table again.
        context = table if mode == "buggy" else json.dumps(
            [p for p in players if p["id"] == captain_id])
        verdict, usage = call_model(
            f"Captain candidate id {captain_id}. Recent history (JSON): "
            f"{json.dumps(history)}\nPlayer context: {context}\n"
            "In at most 60 words: confirm or reject this captain pick and why. "
            "If history is empty, say so explicitly.")
        stats["model_calls"] += 1
        stats["input_tokens"] += usage["prompt_tokens"]
        stats["output_tokens"] += usage["completion_tokens"]

        stats["wall_seconds"] = round(time.time() - t0, 2)
        stats["captain_id"] = captain_id
        stats["shortlist"] = shortlist.strip()
        stats["verdict"] = verdict.strip()
        agent_span.set_attributes({
            "gen_ai.usage.input_tokens": stats["input_tokens"],
            "gen_ai.usage.output_tokens": stats["output_tokens"],
            "app.model_calls": stats["model_calls"],
            "app.tool_calls": stats["tool_calls"],
            "app.silent_failures": stats["silent_failures"],
        })
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["buggy", "fixed"], required=True)
    args = ap.parse_args()
    os.makedirs(os.path.join(HERE, "evidence"), exist_ok=True)
    transport = init_sentry(args.mode)
    stats = run_agent(args.mode)
    sentry_sdk.flush(timeout=30)
    if transport is not None:
        spans = []
        for item in transport.items:
            payload = item["payload"] or {}
            for span in payload.get("spans", []) if isinstance(payload, dict) else []:
                spans.append(span)
            if item["type"] in ("span", "transaction") and isinstance(payload, dict) and payload.get("spans") is None:
                spans.append(payload)
        with open(os.path.join(HERE, "evidence", f"spans-{args.mode}.json"), "w") as f:
            json.dump({"items": transport.items}, f, indent=1, default=str)
        stats["envelope_items"] = len(transport.items)
    with open(os.path.join(HERE, "evidence", f"run-{args.mode}.json"), "w") as f:
        json.dump(stats, f, indent=1)
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
