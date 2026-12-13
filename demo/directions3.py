"""Three more directions: a receipt, a seismograph, a threshold.

No cards, no tables, no dashboard furniture. All three read the same real
session captured in demo/ui_snapshot.json.
"""

import html
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SNAPSHOT = os.path.join(HERE, "ui_snapshot.json")


def esc(value):
    return html.escape(str(value))


def clock(epoch):
    return time.strftime("%H:%M:%S", time.gmtime(epoch))


def short(value, limit=54):
    value = str(value)
    return value if len(value) <= limit else value[: limit - 1] + "\u2026"


def world_of(item):
    tool = item["tool"]
    args = item.get("args") or {}
    if tool.startswith("fs."):
        return "filesystem \u00b7 %s" % short(args.get("path", ""), 40)
    if tool == "http.fetch":
        url = args.get("url", "")
        host = url.split("//")[-1].split("/")[0] if "//" in url else url
        return "network \u00b7 %s" % host
    if tool == "mail.send":
        return "outbox \u00b7 %s" % args.get("to", "")
    if tool == "exec.run":
        return "process \u00b7 shell"
    return "unknown"


# ---------------------------------------------------------------- direction G
def direction_g(data):
    m = data["manifest"]
    items = []
    for item in data["decisions"]:
        if item["decision"] == "ask":
            continue
        label = {"allow": "ALLOW", "deny": "DENY"}[item["decision"]]
        items.append(
            """<div class="item">
      <div class="l1"><span class="tool">%s</span><span class="verdict %s">%s</span></div>
      <div class="l2">%s</div>
      <div class="l3"><span>%s</span><span>%sus</span></div>
    </div>"""
            % (
                esc(item["tool"]),
                item["decision"],
                label,
                esc(short(item["target"], 44)),
                esc(item["rule"]),
                esc("%.0f" % item["us"]),
            )
        )
    held = data["pending"][0] if data["pending"] else None
    if held:
        held_block = """<div class="held">
      <div class="heldtitle">AWAITING SIGNATURE</div>
      <div class="heldbody">%s<br><span class="dim">%s</span></div>
      <div class="heldactions">[ APPROVE ]&nbsp;&nbsp;[ REFUSE ]</div>
    </div>""" % (esc(held["tool"]), esc(", ".join("%s=%s" % (k, v) for k, v in sorted(held["args"].items()) if k not in ("body",))))
    else:
        held_block = ""

    def total(label, value):
        return '<div class="total"><span>%s</span><span class="dots"></span><span>%s</span></div>' % (label, value)

    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>failsafe, receipt</title>
<style>
  * { box-sizing:border-box; }
  body { margin:0; background:#d9d4c7; font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace; color:#1b1a17; }
  .roll { width:436px; margin:44px auto 60px; }
  .paper { background:#f8f6f0; border:1px solid #c9c3b4; box-shadow:7px 7px 0 #c2bcac; padding:26px 26px 20px; }
  .brand { font-size:13px; letter-spacing:.42em; }
  .sub { font-size:9px; letter-spacing:.28em; color:#6d675c; margin-top:5px; }
  .dash { border-top:1px dashed #a9a294; margin:14px 0 12px; }
  .meta { font-size:10.5px; line-height:1.75; color:#33302a; }
  .meta span { color:#6d675c; display:inline-block; width:64px; }
  .item { padding:9px 0; border-top:1px dotted #bdb6a7; }
  .item:first-child { border-top:0; }
  .l1 { display:flex; justify-content:space-between; font-size:12px; }
  .verdict { font-size:10px; letter-spacing:.16em; }
  .verdict.allow { color:#1b1a17; }
  .verdict.deny { color:#9c2a20; }
  .l2 { font-size:10.5px; color:#4a463d; margin-top:2px; word-break:break-all; }
  .l3 { display:flex; justify-content:space-between; font-size:9.5px; color:#7a7468; margin-top:2px; }
  .held { border:1px dashed #8d8577; padding:12px 14px 12px; margin:16px 0 4px; }
  .heldtitle { font-size:9.5px; letter-spacing:.28em; text-align:center; color:#6d675c; }
  .heldbody { font-size:11px; margin:9px 0 10px; line-height:1.6; }
  .dim { color:#6d675c; font-size:10px; }
  .heldactions { font-size:10.5px; letter-spacing:.06em; text-align:center; }
  .totals { margin-top:16px; border-top:1px dashed #a9a294; padding-top:10px; }
  .total { display:flex; align-items:baseline; font-size:11px; padding:2px 0; }
  .total .dots { flex:1; border-bottom:1px dotted #b3ac9d; margin:0 8px 3px; }
  .double { border-top:3px double #1b1a17; margin:12px 0 10px; }
  .foot { font-size:9.5px; color:#5c574d; line-height:1.7; display:flex; justify-content:space-between; }
  .tear { display:block; width:100%%; height:16px; }
  .stub { background:#efebe1; border:1px solid #c9c3b4; border-top:0; box-shadow:7px 7px 0 #c2bcac; padding:10px 26px 12px; font-size:9px; letter-spacing:.14em; color:#6d675c; text-align:center; }
  .copy { width:392px; margin:14px auto 0; background:#eeeae0; border:1px solid #c9c3b4; padding:12px 18px 14px; box-shadow:5px 5px 0 #c2bcac; text-align:center; }
  .copyline { font-size:8.5px; letter-spacing:.16em; color:#6d675c; line-height:1.9; }
</style></head>
<body><div class="roll">
  <div class="paper">
    <div class="brand">FAILSAFE</div>
    <div class="sub">DECISION RECEIPT</div>
    <div class="dash"></div>
    <div class="meta">
      <div><span>SESSION</span>%s</div>
      <div><span>AGENT</span>%s</div>
      <div><span>OPENED</span>%s UTC</div>
      <div><span>SIGNED</span>ed25519 %s</div>
    </div>
    <div class="dash"></div>
    %s
    %s
    <div class="totals">
      %s
      %s
      %s
      %s
    </div>
    <div class="double"></div>
    <div class="foot"><span>LEDGER %d ENTRIES</span><span>CHAIN %s</span></div>
  </div>
  <svg class="tear" viewBox="0 0 436 16" preserveAspectRatio="none" aria-hidden="true">
    <path d="M0 0 H436 V6 L428 14 L420 6 L412 14 L404 6 L396 14 L388 6 L380 14 L372 6 L364 14 L356 6 L348 14 L340 6 L332 14 L324 6 L316 14 L308 6 L300 14 L292 6 L284 14 L276 6 L268 14 L260 6 L252 14 L244 6 L236 14 L228 6 L220 14 L212 6 L204 14 L196 6 L188 14 L180 6 L172 14 L164 6 L156 14 L148 6 L140 14 L132 6 L124 14 L116 6 L108 14 L100 6 L92 14 L84 6 L76 14 L68 6 L60 14 L52 6 L44 14 L36 6 L28 14 L20 6 L12 14 L4 6 L0 0 Z" fill="#f8f6f0" stroke="#c9c3b4" stroke-width="1"/>
  </svg>
  <div class="stub">TEAR HERE \u00b7 THE COPY BELOW IS THE LEDGER</div>
  <div class="copy">
    <div class="copyline">LEDGER COPY</div>
    <div class="copyline">%d ENTRIES \u00b7 SHA256 %s</div>
    <div class="copyline">SIGNED fk-ledger-1 \u00b7 CHAIN %s</div>
  </div>
</div></body></html>""" % (
        esc(data["session"]),
        esc(m["subject"]),
        esc(clock(data["started_at"])),
        esc(m["key_id"]),
        "\n    ".join(items),
        held_block,
        total("ALLOWED", data["counts"]["allowed"]),
        total("DENIED", data["counts"]["denied"]),
        total("HELD FOR A HUMAN", data["counts"]["held"]),
        total("CAPABILITY PASSES", len(data["passes"])),
        data["ledger"]["entries"],
        "INTACT" if data["ledger"]["ok"] else "BROKEN",
        data["ledger"]["entries"],
        esc(m["sha256"][:24] + "\u2026"),
        "INTACT" if data["ledger"]["ok"] else "BROKEN",
    )


# ---------------------------------------------------------------- direction H
def direction_h(data):
    t0 = data["started_at"]
    span = max(1.0, data["captured_at"] - t0 + 0.6)
    width, height = 1440, 320
    left, right = 78, 1362
    base = 110

    def x_of(at):
        return left + (at - t0) / span * (right - left)

    marks = []
    labels = []
    for index, item in enumerate(data["decisions"]):
        x = x_of(item["at"])
        if item["decision"] == "allow":
            marks.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#1a1a18" stroke-width="1"/>' % (x, base, x, base - 20))
            marks.append('<circle cx="%.1f" cy="%d" r="3.2" fill="#1a1a18"/>' % (x, base - 20))
            y = base - 32 if index % 2 == 0 else base - 46
            labels.append('<text x="%.1f" y="%d" class="tick" text-anchor="middle">%s</text>' % (x, y, esc(item["tool"])))
        elif item["decision"] == "deny":
            depth = 140
            marks.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#a3231b" stroke-width="1.2"/>' % (x, base, x, base + depth))
            marks.append('<path d="M%.1f %d l5 8 l-10 0 z" fill="#a3231b"/>' % (x, base + depth))
            labels.append('<text x="%.1f" y="%d" class="rule" text-anchor="middle">%s</text>' % (x, base + depth + 18 + (0 if index % 2 == 0 else 14), esc(item["rule"])))
        else:
            nxt = data["decisions"][index + 1]["at"] if index + 1 < len(data["decisions"]) else data["captured_at"]
            x2 = x_of(nxt)
            marks.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#1a1a18" stroke-width="1"/>' % (x, base, x, base - 58))
            marks.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#1a1a18" stroke-width="2.4"/>' % (x, base - 58, x2, base - 58))
            marks.append('<rect x="%.1f" y="%d" width="6" height="6" fill="#f4f2ec" stroke="#1a1a18"/>' % (x - 3, base - 61))
            labels.append('<text x="%.1f" y="%d" class="tick" text-anchor="start">held</text>' % (x + 8, base - 66))

    ticks = []
    step = 1 if span < 16 else 2
    second = 0
    while second <= span:
        x = x_of(t0 + second)
        ticks.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#cfc9bb" stroke-width="1"/>' % (x, base + 4, x, base + 10))
        ticks.append('<text x="%.1f" y="%d" class="axis" text-anchor="middle">%ds</text>' % (x, base + 26, second))
        second += step

    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>failsafe, trace</title>
<style>
  * { box-sizing:border-box; }
  body { margin:0; background:#f4f2ec; color:#1a1a18; font-family:-apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif; }
  .top { display:flex; align-items:baseline; justify-content:space-between; padding:34px 44px 0; }
  .brand { font-family: ui-monospace, Menlo, monospace; font-size:13px; letter-spacing:.4em; }
  .session { font-family: ui-monospace, Menlo, monospace; font-size:10.5px; color:#6f6a60; letter-spacing:.08em; }
  h1 { font-size:19px; font-weight:500; margin:26px 44px 4px; letter-spacing:-.01em; }
  .lede { margin:0 44px; font-size:13px; color:#5f5a51; max-width:64ch; }
  .counts { margin:14px 44px 0; font-family: ui-monospace, Menlo, monospace; font-size:11px; color:#4a463d; letter-spacing:.04em; }
  .counts b { font-weight:600; }
  svg { display:block; width:100%%; height:auto; margin-top:6px; }
  .tick { font-family: ui-monospace, Menlo, monospace; font-size:9.5px; fill:#6f6a60; letter-spacing:.02em; }
  .rule { font-family: ui-monospace, Menlo, monospace; font-size:9.5px; fill:#a3231b; }
  .axis { font-family: ui-monospace, Menlo, monospace; font-size:9px; fill:#8b8579; }
  .legend { display:flex; gap:26px; padding:0 44px 40px; font-family: ui-monospace, Menlo, monospace; font-size:10px; color:#4a463d; }
  .legend span b { font-weight:600; }
</style></head>
<body>
  <div class="top"><span class="brand">FAILSAFE</span><span class="session">%s \u00b7 %.1f seconds \u00b7 %.0f decisions</span></div>
  <h1>One session, one trace.</h1>
  <p class="lede">Width is time. A tick above the line is a call that passed. A spike below is a call that stopped at the boundary, with the rule that stopped it. A plateau is a call waiting on a person.</p>
  <div class="counts"><b>%d</b> allowed &nbsp;\u00b7&nbsp; <b>%d</b> denied &nbsp;\u00b7&nbsp; <b>%d</b> held &nbsp;\u00b7&nbsp; <b>%d</b> ledger entries &nbsp;\u00b7&nbsp; chain %s</div>
  <svg viewBox="0 0 %d %d" role="img" aria-label="decision trace">
    <line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#1a1a18" stroke-width="1.2"/>
    %s
    %s
    %s
  </svg>
  <div class="legend"><span><b>tick</b> allowed</span><span><b>spike</b> denied, rule printed at the break</span><span><b>plateau</b> held for a human</span></div>
</body></html>""" % (
        esc(data["session"]),
        span,
        len(data["decisions"]),
        data["counts"]["allowed"],
        data["counts"]["denied"],
        data["counts"]["held"],
        data["ledger"]["entries"],
        "intact" if data["ledger"]["ok"] else "broken",
        width,
        height,
        left,
        base,
        right,
        base,
        "\n    ".join(ticks),
        "\n    ".join(marks),
        "\n    ".join(labels),
    )


# ---------------------------------------------------------------- direction I
def direction_i(data):
    m = data["manifest"]
    width, height = 1440, 930
    line_x = 720
    top = 160
    step = 72

    rows = []
    for index, item in enumerate(data["decisions"]):
        y = top + index * step
        left_text = (
            '<text x="%d" y="%d" class="tool" text-anchor="end">%s</text>'
            '<text x="%d" y="%d" class="arg" text-anchor="end">%s</text>'
            % (line_x - 40, y - 2, esc(item["tool"]), line_x - 40, y + 16, esc(short(item["target"], 46)))
        )
        if item["decision"] == "allow":
            mark = (
                '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#1a1a18" stroke-width="1"/>'
                '<rect x="%d" y="%d" width="7" height="7" fill="#1a1a18"/>'
                '<text x="%d" y="%d" class="world">%s</text>'
                '<text x="%d" y="%d" class="tag">allowed</text>'
                % (line_x - 24, y + 6, line_x + 26, y + 6, line_x + 26, y + 3, line_x + 46, y + 11, esc(world_of(item)), line_x + 46, y - 6)
            )
        elif item["decision"] == "deny":
            mark = (
                '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#a3231b" stroke-width="1.2"/>'
                '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#a3231b" stroke-width="4"/>'
                '<text x="%d" y="%d" class="stoprule">%s</text>'
                '<text x="%d" y="%d" class="tag">denied, stopped here</text>'
                % (line_x - 24, y + 6, line_x - 3, y + 6, line_x, y - 2, line_x, y + 14, line_x + 16, y - 2, esc(item["rule"]), line_x + 16, y + 16)
            )
        else:
            mark = (
                '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#1a1a18" stroke-width="1"/>'
                '<circle cx="%d" cy="%d" r="5" fill="#f4f2ec" stroke="#1a1a18" stroke-width="1.4"/>'
                '<text x="%d" y="%d" class="tag">held, waiting for a signature</text>'
                % (line_x - 24, y + 6, line_x - 5, y + 6, line_x, y + 6, line_x + 16, y - 4)
            )
        rows.append(left_text + mark)

    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>failsafe, the threshold</title>
<style>
  * { box-sizing:border-box; }
  body { margin:0; background:#f4f2ec; color:#1a1a18; font-family:-apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif; }
  .top { display:flex; align-items:baseline; justify-content:space-between; padding:30px 44px 0; }
  .brand { font-family: ui-monospace, Menlo, monospace; font-size:13px; letter-spacing:.4em; }
  .session { font-family: ui-monospace, Menlo, monospace; font-size:10.5px; color:#6f6a60; }
  h1 { font-size:20px; font-weight:500; margin:20px 44px 4px; letter-spacing:-.01em; }
  .lede { margin:0 44px; font-size:13px; color:#5f5a51; max-width:70ch; }
  .sides { display:flex; justify-content:space-between; margin:22px 44px 0; font-family: ui-monospace, Menlo, monospace; font-size:9.5px; letter-spacing:.24em; color:#6f6a60; }
  svg { display:block; width:100%%; height:auto; }
  .tool { font-family: ui-monospace, Menlo, monospace; font-size:12.5px; fill:#1a1a18; }
  .arg { font-family: ui-monospace, Menlo, monospace; font-size:10.5px; fill:#6f6a60; }
  .world { font-family: ui-monospace, Menlo, monospace; font-size:10.5px; fill:#3d3a34; }
  .tag { font-family: ui-monospace, Menlo, monospace; font-size:9px; fill:#8b8579; letter-spacing:.12em; }
  .stoprule { font-family: ui-monospace, Menlo, monospace; font-size:10.5px; fill:#a3231b; }
  .foot { display:flex; justify-content:space-between; padding:0 44px 34px; font-family: ui-monospace, Menlo, monospace; font-size:10.5px; color:#4a463d; }
</style></head>
<body>
  <div class="top"><span class="brand">FAILSAFE</span><span class="session">%s</span></div>
  <h1>Everything the agent tried, and the line it had to cross.</h1>
  <p class="lede">Left is what the agent asked for. Right is where it would have landed. Every call has to cross the same line, and the monitor is what stands on it.</p>
  <div class="sides"><span>THE AGENT</span><span>THE WORLD</span></div>
  <svg viewBox="0 0 %d %d" role="img" aria-label="the threshold">
    <line x1="%d" y1="104" x2="%d" y2="%d" stroke="#1a1a18" stroke-width="1.4"/>
    <text x="%d" y="88" class="tag" text-anchor="middle">THE BOUNDARY</text>
    %s
  </svg>
  <div class="foot"><span>%d allowed \u00b7 %d denied \u00b7 %d held</span><span>signature %s \u00b7 ledger %d entries \u00b7 chain %s</span></div>
</body></html>""" % (
        esc(data["session"]),
        width,
        height,
        line_x,
        line_x,
        height - 60,
        line_x,
        "\n    ".join(rows),
        data["counts"]["allowed"],
        data["counts"]["denied"],
        data["counts"]["held"],
        "valid" if m["signature"] == "valid" else "INVALID",
        data["ledger"]["entries"],
        "intact" if data["ledger"]["ok"] else "broken",
    )


DIRECTIONS = [
    ("g-receipt", "G. Live receipt", direction_g, 760, 1140),
    ("h-seismograph", "H. Seismograph", direction_h, 1440, 566),
    ("i-threshold", "I. Threshold", direction_i, 1440, 1150),
]


def main():
    with open(SNAPSHOT, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    for slug, title, render, width, height in DIRECTIONS:
        html_path = os.path.join(HERE, slug + ".html")
        with open(html_path, "w", encoding="utf-8") as fh:
            fh.write(render(data))
        png_path = os.path.join(HERE, slug + ".png")
        subprocess.run([
            "google-chrome", "--headless", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
            "--force-device-scale-factor=1.5", "--window-size=%d,%d" % (width, height),
            "--screenshot=%s" % png_path, "file://" + html_path,
        ], check=True, capture_output=True)
        print("wrote %s" % png_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
