# CaptainScout — publish checklist (checked 18 Dec 2026 ~01:35 WIB)

Deadline: 27 Dec 2026. DEV account @nestic active. Sentry org nestic-c5,
project captainscout. Nothing published yet; publish needs Emanuel's go-ahead
on the final draft.

## Verified from evidence files

- Narrative pair used in the draft (live Sentry runs, Haaland both modes):
  - buggy `captainscout-buggy-8a76d67a`: 89,934 in / 106 out, 19.27s,
    1 silent failure, verdict Reject Haaland ("history empty").
    Source: evidence/run-buggy-live.json
  - fixed `captainscout-fixed-11440f2f`: 1,380 in / 87 out, 7.91s,
    0 silent failures, verdict Confirm Haaland.
    Source: evidence/run-fixed-live.json
- Draft table updated 18 Dec to this pair (was mixing offline-run wall/output).

## Mismatch found — fix before publishing

- The saved screenshot PDFs (evidence/agents-overview.pdf,
  waterfall-buggy.pdf, waterfall-fixed.pdf) are from the *second* live pair:
  buggy e0761079 (90,038 total tokens) and fixed fec2639e (1,465 total),
  where fixed shortlisted Wirtz (player_id 366) and rejected him on real
  history. That does not match the draft's "Confirm Haaland" verdict.
- Converting the PDFs to PNG works (evidence/*.png exist) but they are
  print-to-PDF renders with raw link text — not publishable screenshots.
- Fix: retake real screenshots in Sentry for the narrative pair
  (buggy-8a76d67a + fixed-11440f2f), or re-run both modes until fixed
  confirms Haaland and screenshot that pair. Do not publish the current
  PNGs as-is.

## Still to do (in order)

1. Retake screenshots (Agents overview + both waterfalls) for one
   consistent pair; upload to DEV and embed in draft Traces section.
2. Demo video 60–90s (both modes + Agents view) or a working demo link;
   embed in draft Demo section.
3. Public repo: agent.py, README.md, requirements.txt, .gitignore ready;
   exclude .venv and evidence/.prompt.txt. Link repo in draft Code section.
4. Final read of dev-post-draft.md; tags devchallenge + sentrychallenge.
5. Publish only after Emanuel approves final draft.

## Update 18 Dec 2026 (subagent run, Emanuel approved continuing)

- Consistent-pair visuals rendered from recorded span/run data:
  evidence/comparison.png, evidence/trace-buggy.png, evidence/trace-fixed.png
  (diagrams, clearly labelled — NOT Sentry UI screenshots).
- Demo video evidence/demo.mp4 (74s, 1280x720) built by make_assets.py.
- Local git repo committed (7504763), secret scan clean, remote set to
  github.com/nestic-id/captainscout. BLOCKER: repo does not exist yet
  (API 404) and gh CLI is not logged in — creating/pushing needs Emanuel's
  GitHub auth (browser login or token via Secure Vault).
- BLOCKER: real Sentry UI screenshots of captainscout-buggy-8a76d67a /
  captainscout-fixed-11440f2f need a live logged-in browser session
  (subagent has no browser). Parent agent: open nestic-c5.sentry.io
  Agents/Conversations, screenshot both waterfalls + overview as PNG,
  replace the diagram embeds in dev-post-draft.md.
- Draft finalized with consistent numbers + asset embeds; NOT published.

## Update 18 Dec 07:44 WIB
- Fresh live pair rerun to Sentry: buggy captainscout-buggy-3ba907ce (89,930 in / 107 out, 15.96s, reject Haaland) + fixed captainscout-fixed-fc0eb89b (1,380 in / 93 out, 5.81s, confirm Haaland). UI verified both traces complete: 5 spans each (invoke_agent + 2 chat + 2 execute_tool), 0 issues. Screenshots taken in browser session; local diagram PNGs + demo regenerated from this pair.
- Remaining: GitHub repo create+push (needs Emanuel GitHub auth), upload demo/PNGs in DEV editor, publish only after Emanuel approves final draft.
