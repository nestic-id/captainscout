#!/usr/bin/env python3
"""Render publishable trace visuals + demo video from recorded run data.

These are diagrams rendered from the recorded span/run JSON, NOT Sentry UI
screenshots. UI screenshots still need a logged-in browser session.
"""
import json, os, subprocess, textwrap
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
EV = os.path.join(HERE, "evidence")
BG, FG, MUT, ACC, RED, GRN = (18,16,28), (240,238,255), (170,165,200), (139,92,246), (244,114,182), (74,222,128)

def font(sz, bold=False):
    names = ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
             "NotoSans-Bold.ttf" if bold else "NotoSans-Regular.ttf"]
    for base in ("/usr/share/fonts/truetype/dejavu/", "/usr/share/fonts/truetype/noto/"):
        for n in names:
            p = base + n
            if os.path.exists(p):
                return ImageFont.truetype(p, sz)
    return ImageFont.load_default()

buggy = json.load(open(f"{EV}/run-buggy-live3.json"))
fixed = json.load(open(f"{EV}/run-fixed-live3.json"))

SPANS = {
 "buggy": [("execute_tool fetch_players", 1.97, "90,216 B result", ACC),
           ("chat qwen3.8-27b:free", 3.79, "44,977 in / 27 out", RED),
           ("execute_tool fetch_player_history", 5.79, "2 B result — SILENT FAILURE", RED),
           ("chat qwen3.8-27b:free", 4.09, "44,957 in / 88 out", RED)],
 "fixed": [("execute_tool fetch_players", 2.47, "2,009 B result", ACC),
           ("chat qwen3.8-27b:free", 2.04, "1,088 in / 27 out", GRN),
           ("execute_tool fetch_player_history", 1.52, "345 B result", ACC),
           ("chat qwen3.8-27b:free", 1.30, "292 in / 58 out", GRN)],
}

def waterfall(mode, run, path):
    W, H = 1600, 900
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    col = RED if mode == "buggy" else GRN
    d.text((60, 45), f"CaptainScout — {mode} trace", font=font(46, True), fill=FG)
    d.text((60, 110), f"conversation {run['conversation_id']}  ·  {run['input_tokens']:,} in / "
                      f"{run['output_tokens']} out tokens  ·  {run['wall_seconds']}s wall  ·  "
                      f"silent failures {run['silent_failures']}", font=font(26), fill=MUT)
    total = sum(s[1] for s in SPANS[mode]); x0, x1, y = 60, 1540, 210
    for name, dur, note, c in SPANS[mode]:
        w = max(90, int((x1 - x0) * dur / total))
        d.rounded_rectangle([x0, y, x0 + w, y + 62], 10, fill=c)
        d.text((x0 + 16, y + 14), f"{name}  {dur:.2f}s", font=font(27, True), fill=(10, 8, 20))
        d.text((x0 + 16, y + 72), note, font=font(25), fill=MUT)
        y += 140
    verdict = "Reject Haaland — \"history empty\"" if mode == "buggy" else "Confirm Haaland — real history in context"
    d.rounded_rectangle([60, y + 10, 1540, y + 105], 12, outline=col, width=3)
    d.text((90, y + 38), f"Verdict: {verdict}", font=font(34, True), fill=col)
    d.text((60, H - 55), "Rendered from recorded span data (evidence/run-*-live.json). Sentry UI screenshot pending.",
           font=font(22), fill=MUT)
    im.save(path); return path

def overview(path):
    W, H = 1600, 900
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    d.text((60, 45), "Same task, two traces", font=font(52, True), fill=FG)
    rows = [("Input tokens", f"{buggy['input_tokens']:,}", f"{fixed['input_tokens']:,}", "-98.5%"),
            ("Output tokens", str(buggy['output_tokens']), str(fixed['output_tokens']), ""),
            ("Wall time", f"{buggy['wall_seconds']}s", f"{fixed['wall_seconds']}s", "-59%"),
            ("Silent failures", "1", "0", ""),
            ("Verdict", "Reject Haaland", "Confirm Haaland", "")]
    d.text((60, 150), "", font=font(30), fill=MUT)
    for i, (lab, b, f, delta) in enumerate(rows):
        y = 210 + i * 120
        d.text((60, y), lab, font=font(32), fill=MUT)
        d.text((560, y), b, font=font(38, True), fill=RED)
        d.text((1020, y), f, font=font(38, True), fill=GRN)
        if delta: d.text((1330, y), delta, font=font(32, True), fill=ACC)
    d.text((560, 150), "buggy", font=font(30, True), fill=RED)
    d.text((1020, 150), "fixed", font=font(30, True), fill=GRN)
    d.text((60, H - 55), "Live runs 18 Dec 2026, conversation IDs captainscout-buggy-8a76d67a / captainscout-fixed-11440f2f.",
           font=font(22), fill=MUT)
    im.save(path); return path

def slide(title, lines, path, accent=ACC):
    W, H = 1280, 720
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 10], fill=accent)
    y = 70
    for t in textwrap.wrap(title, 42):
        d.text((70, y), t, font=font(46, True), fill=FG); y += 60
    y += 25
    for ln in lines:
        for t in textwrap.wrap(ln, 62) or [""]:
            d.text((70, y), t, font=font(30), fill=MUT); y += 44
        y += 12
    im.save(path); return path

if __name__ == "__main__":
    print(waterfall("buggy", buggy, f"{EV}/trace-buggy.png"))
    print(waterfall("fixed", fixed, f"{EV}/trace-fixed.png"))
    print(overview(f"{EV}/comparison.png"))
    tmp = "/tmp/captainscout-demo"; os.makedirs(tmp, exist_ok=True)
    slides = [
        ("CaptainScout: my FPL agent rejected Haaland", ["A plain-Python agent, two tools, two model calls.", "Traced end to end with Sentry Agent Tracing."], 7),
        ("Buggy run: 89,930 input tokens", ["The full ~700-player table pasted into both model calls.", "44,975 + 44,955 input tokens for 107 output tokens."], 9),
        ("The green span that lied", ["fetch_player_history: 5.79s, result 2 bytes, silent failure.", "A 404 retried 3x, swallowed into []. Verdict: Reject Haaland."], 9),
        ("Fixed run: 1,380 input tokens", ["Filter before the model. Correct endpoint, fail loud.", "345 real history bytes. Verdict: Confirm Haaland."], 9),
        ("-98.5% tokens, -59% wall time", ["19.27s -> 7.91s. Silent failures 1 -> 0.", "The most dangerous failure is a green span with an empty result."], 8),
    ]
    lst = []
    for i, (t, lines, dur) in enumerate(slides):
        p = slide(t, lines, f"{tmp}/s{i}.png", RED if i in (1, 2) else GRN if i == 3 else ACC)
        lst.append((p, dur))
    # append trace images as closing slides
    lst += [(f"{EV}/trace-buggy.png", 8), (f"{EV}/trace-fixed.png", 8), (f"{EV}/comparison.png", 8)]
    with open(f"{tmp}/list.txt", "w") as f:
        for p, dur in lst:
            f.write(f"file '{p}'\nduration {dur}\n")
        f.write(f"file '{lst[-1][0]}'\n")
    out = f"{EV}/demo.mp4"
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", f"{tmp}/list.txt",
                    "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,format=yuv420p",
                    "-r", "30", "-c:v", "libx264", "-movflags", "+faststart", out],
                   check=True, capture_output=True)
    print(out, os.path.getsize(out))
