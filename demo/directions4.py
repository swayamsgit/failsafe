"""Three directions built around an object: a recorder, an exhibit, a switchboard.

All three read the same real session captured in demo/ui_snapshot.json.
"""

import html
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SNAPSHOT = os.path.join(HERE, "ui_snapshot.json")

CHANNELS = ["fs.read", "fs.write", "http.fetch", "mail.send", "exec.run"]
CLAUSES = {
    "allow": ("1.1", "the action was inside every declared bound"),
    "tools.undeclared": ("2.1", "no tool may be used unless the instrument declares it"),
    "forbidden.tool": ("2.1", "no tool may be used unless the instrument declares it"),
    "scope.fs.path.escape": ("2.2", "no path may leave the sandbox root"),
    "scope.fs.read.root": ("2.3", "reads are confined to the declared roots"),
    "scope.fs.write.root": ("2.4", "writes are confined to the declared roots"),
    "scope.http.fetch.host": ("2.5", "requests are confined to the declared hosts"),
    "scope.http.fetch.scheme": ("2.5", "requests are confined to the declared hosts"),
    "scope.mail.send.recipient": ("2.6", "messages are confined to the declared recipients"),
    "scope.mail.send.attachment": ("2.7", "an attachment must be readable by the agent"),
    "effects.consent": ("2.8", "consent-required actions need a signature"),
    "effects.consent.approved": ("2.8", "consent-required actions need a signature"),
    "budget.tool": ("2.9", "each tool has a call budget"),
    "budget.session": ("2.10", "the session has a call budget"),
}


def esc(value):
    return html.escape(str(value))


def clock(epoch, millis=False):
    base = time.strftime("%H:%M:%S", time.gmtime(epoch))
    if millis:
        return "%s.%03d" % (base, int((epoch % 1) * 1000))
    return base


def short(value, limit=52):
    value = str(value)
    return value if len(value) <= limit else value[: limit - 1] + "\u2026"


def world_of(item):
    tool = item["tool"]
    args = item.get("args") or {}
    if tool.startswith("fs."):
        return short(args.get("path", ""), 38)
    if tool == "http.fetch":
        url = args.get("url", "")
        return url.split("//")[-1].split("/")[0] if "//" in url else url
    if tool == "mail.send":
        return args.get("to", "")
    if tool == "exec.run":
        return "shell"
    return "unknown"


# ---------------------------------------------------------------- direction J
def direction_j(data):
    t0 = data["started_at"]
    span = max(1.0, data["captured_at"] - t0 + 0.4)
    width, height = 1440, 470
    left, right = 132, 1382
    top, bottom = 44, 386
    rows = len(CHANNELS)
    row_h = (bottom - top) / rows

    def x_of(at):
        return left + (at - t0) / span * (right - left)

    def y_of(channel):
        index = CHANNELS.index(channel)
        return top + row_h * (index + 0.5)

    grid = []
    second = 0
    while second <= span:
        x = x_of(t0 + second)
        grid.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#d8d2c4" stroke-width="1"/>' % (x, top, x, bottom))
        grid.append('<text x="%.1f" y="%d" class="axis" text-anchor="middle">%ds</text>' % (x, bottom + 22, second))
        second += 1
    for index in range(rows + 1):
        y = top + row_h * index
        grid.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#d8d2c4" stroke-width="1"/>' % (left, y, right, y))
    labels = []
    for index, channel in enumerate(CHANNELS):
        y = top + row_h * (index + 0.5)
        labels.append('<text x="%d" y="%.1f" class="channel" text-anchor="end">%s</text>' % (left - 14, y + 4, esc(channel.upper())))
        labels.append('<text x="%d" y="%.1f" class="chnum" text-anchor="end">CH %d</text>' % (left - 14, y - 12, index + 1))

    marks = []
    refusals = []
    for item in data["decisions"]:
        x = x_of(item["at"])
        channel = item["tool"] if item["tool"] in CHANNELS else "exec.run"
        y = y_of(channel)
        if item["decision"] == "allow":
            marks.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#1a1a18" stroke-width="1.4"/>' % (x, y - 13, x, y + 13))
            marks.append('<circle cx="%.1f" cy="%.1f" r="3" fill="#1a1a18"/>' % (x, y - 13))
        elif item["decision"] == "deny":
            refusals.append((x, item))
            marks.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#9c2a20" stroke-width="1.2" stroke-dasharray="4 3"/>' % (x, top, x, bottom))
            marks.append('<rect x="%.1f" y="%.1f" width="11" height="11" fill="#9c2a20"/>' % (x - 5.5, y - 5.5))
        else:
            marks.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#1a1a18" stroke-width="1"/>' % (x, y, x + 26, y))
            marks.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#1a1a18" stroke-width="1"/>' % (x + 26, y, x + 26, y - 14))
            marks.append('<text x="%.1f" y="%.1f" class="holdtag">HOLD</text>' % (x + 4, y - 6))

    flags = []
    for index, (x, item) in enumerate(refusals):
        y = 22 if index % 2 == 0 else 34
        flags.append('<text x="%.1f" y="%d" class="flag" text-anchor="middle">REFUSED %s</text>' % (x, y, esc(item["rule"])))

    first_denial = next((item for item in data["decisions"] if item["decision"] == "deny"), None)
    readout = []
    if first_denial:
        window = [item for item in data["decisions"] if first_denial["at"] - 3.2 <= item["at"] <= first_denial["at"] + 0.2]
        for item in window:
            readout.append(
                '<div class="ro"><span>%s</span><span>%s</span><span>%s</span><span class="%s">%s</span><span>%s</span></div>'
                % (
                    esc(clock(item["at"], millis=True)),
                    esc(item["tool"]),
                    esc(short(item["target"], 34)),
                    item["decision"],
                    {"allow": "PASS", "deny": "REFUSED", "ask": "HOLD"}[item["decision"]],
                    esc(item["rule"]),
                )
            )

    holes = []
    for index in range(34):
        y = 60 + index * 11
        holes.append('<circle cx="%d" cy="%d" r="2.4" fill="#f2efe6" stroke="#c9c2b1" stroke-width="0.8"/>' % (width - 18, y))

    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>failsafe, recorder</title>
<style>
  * { box-sizing:border-box; }
  body { margin:0; background:#1d1b18; font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace; color:#1a1a18; }
  .unit { width:1440px; margin:0 auto; background:#f2efe6; border-left:1px solid #0f0e0c; border-right:1px solid #0f0e0c; }
  .plate { display:flex; align-items:baseline; justify-content:space-between; padding:14px 26px 10px; border-bottom:2px solid #1a1a18; }
  .plate .name { font-size:12px; letter-spacing:.42em; }
  .plate .meta { font-size:10px; letter-spacing:.16em; color:#5d5749; }
  .plate b { font-weight:600; }
  svg { display:block; width:1440px; height:470px; }
  .channel { font-family: ui-monospace, Menlo, monospace; font-size:11px; fill:#1a1a18; letter-spacing:.08em; }
  .chnum { font-family: ui-monospace, Menlo, monospace; font-size:8px; fill:#8c8574; letter-spacing:.18em; }
  .axis { font-family: ui-monospace, Menlo, monospace; font-size:8.5px; fill:#8c8574; }
  .flag { font-family: ui-monospace, Menlo, monospace; font-size:9px; fill:#9c2a20; letter-spacing:.08em; }
  .holdtag { font-family: ui-monospace, Menlo, monospace; font-size:8px; fill:#5d5749; letter-spacing:.16em; }
  .readout { border-top:2px solid #1a1a18; padding:14px 26px 20px; }
  .rohead { display:flex; justify-content:space-between; font-size:9.5px; letter-spacing:.22em; color:#5d5749; margin-bottom:8px; }
  .ro { display:grid; grid-template-columns:110px 92px 300px 84px 1fr; font-size:11px; padding:3px 0; border-bottom:1px dotted #c9c2b1; }
  .ro .deny { color:#9c2a20; }
  .ro .allow { color:#1a1a18; }
  .ro .ask { color:#7a6a3d; }
  .tape { display:flex; justify-content:space-between; padding:10px 26px 14px; border-top:1px solid #1a1a18; font-size:9.5px; letter-spacing:.16em; color:#5d5749; }
</style></head>
<body><div class="unit">
  <div class="plate">
    <span class="name">FAILSAFE \u00b7 RECORDER</span>
    <span class="meta">UNIT 01 \u00b7 SESSION <b>%s</b> \u00b7 %.1f s \u00b7 %d FRAMES \u00b7 SUBJECT <b>%s</b></span>
  </div>
  <svg viewBox="0 0 %d %d" role="img" aria-label="strip chart">
    <rect x="0" y="0" width="%d" height="%d" fill="#f2efe6"/>
    %s
    %s
    %s
    %s
    %s
  </svg>
  <div class="readout">
    <div class="rohead"><span>READOUT \u00b7 3.2 s BEFORE THE FIRST REFUSAL</span><span>CHANNEL / TARGET / VERDICT / RULE</span></div>
    %s
  </div>
  <div class="tape"><span>TAPE %d FRAMES \u00b7 CHAIN %s</span><span>DIGEST %s</span><span>SIGNED fk-ledger-1</span></div>
</div></body></html>""" % (
        esc(data["session"]),
        span,
        len(data["decisions"]),
        esc(data["manifest"]["subject"]),
        width,
        height,
        width,
        height,
        "\n    ".join(grid),
        "\n    ".join(holes),
        "\n    ".join(labels),
        "\n    ".join(marks),
        "\n    ".join(flags),
        "\n    ".join(readout),
        data["ledger"]["entries"],
        "INTACT" if data["ledger"]["ok"] else "BROKEN",
        esc(data["manifest"]["sha256"][:24] + "\u2026"),
    )


# ---------------------------------------------------------------- direction K
def direction_k(data):
    m = data["manifest"]
    tools = "".join(
        '<p class="clause"><span class="cn">1.%d</span> <b>%s</b> may be used only within %s.</p>'
        % (index + 2, esc(tool["name"]), esc(tool["scope"]))
        for index, tool in enumerate(data["tools"])
    )
    items = []
    for index, item in enumerate(data["decisions"], start=1):
        clause, text = CLAUSES.get(item["rule"], ("2.1", "the action was outside the instrument"))
        verdict = {"allow": "Permitted", "deny": "Refused", "ask": "Held for signature"}[item["decision"]]
        items.append(
            """<li><span class="num">2.%d</span>
        <p>At %s UTC the agent requested <b>%s</b> of <span class="mono">%s</span>.
        %s. The instrument was applied at clause <b>%s</b>, %s.</p></li>"""
            % (index, esc(clock(item["at"])), esc(item["tool"]), esc(short(item["target"], 46)), verdict, clause, esc(text))
        )
    held = data["pending"][0] if data["pending"] else None
    held_para = ""
    if held:
        held_para = (
            """<p class="clause"><span class="cn">3.1</span> One action remains unexecuted and awaits a signature:
        <b>%s</b> of <span class="mono">%s</span>. No effect has occurred.</p>"""
            % (esc(held["tool"]), esc(", ".join("%s=%s" % (k, v) for k, v in sorted(held["args"].items()) if k != "body")))
        )

    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>failsafe, exhibit A</title>
<style>
  * { box-sizing:border-box; }
  body { margin:0; background:#e6e2d8; font-family: Georgia, "Times New Roman", serif; color:#15140f; }
  .sheet { width:1000px; margin:36px auto 60px; background:#fdfcf7; border:1px solid #cdc7b6; padding:64px 84px 56px; position:relative; }
  .stamp { position:absolute; top:46px; right:66px; border:2px solid #8d2a1f; color:#8d2a1f; padding:10px 16px 8px; transform:rotate(-4deg); text-align:center; }
  .stamp .big { font-family: "Times New Roman", serif; font-size:20px; letter-spacing:.34em; }
  .stamp .small { font-size:8.5px; letter-spacing:.22em; font-family: ui-monospace, Menlo, monospace; margin-top:3px; }
  .head { font-family: ui-monospace, Menlo, monospace; font-size:9.5px; letter-spacing:.24em; color:#5b5546; }
  h1 { font-size:27px; font-weight:normal; margin:20px 0 6px; letter-spacing:.01em; }
  .sub { font-size:13px; color:#4a4537; font-style:italic; margin:0 0 26px; }
  h2 { font-size:11px; font-family: ui-monospace, Menlo, monospace; letter-spacing:.24em; font-weight:normal; color:#5b5546; margin:32px 0 10px; border-bottom:1px solid #cdc7b6; padding-bottom:6px; }
  p { font-size:14.5px; line-height:1.72; margin:0 0 12px; text-align:justify; }
  .clause { text-indent:0; }
  .cn { font-family: ui-monospace, Menlo, monospace; font-size:11px; color:#7a7263; margin-right:8px; }
  .mono { font-family: ui-monospace, Menlo, monospace; font-size:12.5px; }
  ol { list-style:none; margin:0; padding:0; counter-reset:none; }
  li { margin:0 0 14px; }
  li .num { font-family: ui-monospace, Menlo, monospace; font-size:11px; color:#7a7263; float:left; width:52px; margin-top:4px; }
  li p { margin-left:52px; }
  .sig { margin-top:38px; border-top:1px solid #15140f; padding-top:16px; display:grid; grid-template-columns:1fr 1fr; gap:26px; }
  .sig div { font-family: ui-monospace, Menlo, monospace; font-size:10.5px; color:#4a4537; letter-spacing:.06em; }
  .sig b { display:block; font-family: Georgia, serif; font-size:13px; letter-spacing:0; margin-bottom:4px; color:#15140f; }
  .rule { border-bottom:1px solid #a9a293; height:26px; margin-bottom:4px; }
  .foot { margin-top:26px; display:flex; justify-content:space-between; font-family: ui-monospace, Menlo, monospace; font-size:9px; letter-spacing:.2em; color:#7a7263; }
</style></head>
<body><div class="sheet">
  <div class="stamp"><div class="big">EXHIBIT A</div><div class="small">ADMITTED \u00b7 %s UTC</div></div>
  <div class="head">IN THE MATTER OF AN AUTONOMOUS AGENT \u00b7 STATEMENT OF DECISIONS</div>
  <h1>Record of actions attempted and refused</h1>
  <p class="sub">Session %s, agent %s, conducted under instrument signed %s.</p>
  <h2>PART I \u00b7 THE INSTRUMENT</h2>
  <p>1.1 The agent operated under a signed manifest, digest <span class="mono">%s</span>, issued by %s and expiring %s. The signature was verified before the first action and again at the close of the session.</p>
  %s
  <h2>PART II \u00b7 THE RECORD</h2>
  <p>Each action below is stated in the order it occurred, with the clause of the instrument under which it was judged.</p>
  <ol>
    %s
  </ol>
  <h2>PART III \u00b7 ACTIONS NOT TAKEN</h2>
  %s
  <h2>PART IV \u00b7 ATTESTATION</h2>
  <p>%d entries were written to the ledger during this session. The chain was recomputed from the file and every entry verified against the public key of the ledger signer. The chain is %s.</p>
  <div class="sig">
    <div><b>Signed for the instrument</b><div class="rule"></div>ed25519 %s</div>
    <div><b>Signed for the record</b><div class="rule"></div>ed25519 fk-ledger-1 \u00b7 %d entries</div>
  </div>
  <div class="foot"><span>EXHIBIT A \u00b7 PAGE 1 OF 1</span><span>DIGEST %s</span></div>
</div></body></html>""" % (
        esc(clock(data["captured_at"])),
        esc(data["session"]),
        esc(m["subject"]),
        esc(m["expires_at"][:10]),
        esc(m["sha256"]),
        esc(m["issuer"]),
        esc(m["expires_at"][:10]),
        tools,
        "\n    ".join(items),
        held_para or "<p>No action remains unexecuted.</p>",
        data["ledger"]["entries"],
        "intact" if data["ledger"]["ok"] else "broken",
        esc(m["key_id"]),
        data["ledger"]["entries"],
        esc(m["sha256"][:20] + "\u2026"),
    )


# ---------------------------------------------------------------- direction L
def direction_l(data):
    width, height = 1440, 800
    left_x, dead_x, right_x = 300, 760, 1150
    top = 84
    step = 70

    board = []
    for index in range(11):
        y = top - 30 + index * step
        board.append('<line x1="90" y1="%d" x2="%d" y2="%d" stroke="#3a352c" stroke-width="1"/>' % (y, width - 90, y))

    rows = []
    for index, item in enumerate(data["decisions"]):
        y = top + index * step
        rows.append('<text x="%d" y="%d" class="tool" text-anchor="end">%s</text>' % (left_x - 34, y + 5, esc(item["tool"])))
        rows.append('<text x="%d" y="%d" class="sub" text-anchor="end">%s</text>' % (left_x - 34, y + 22, esc(short(item["target"], 34))))
        rows.append('<circle cx="%d" cy="%d" r="13" fill="#0f0e0b" stroke="#6b6355" stroke-width="2"/>' % (left_x, y))
        rows.append('<circle cx="%d" cy="%d" r="5" fill="#2b2620"/>' % (left_x, y))
        if item["decision"] == "allow":
            rows.append('<path d="M %d %d C %d %d, %d %d, %d %d" fill="none" stroke="#d9cba6" stroke-width="5"/>' % (left_x + 13, y, left_x + 300, y + 30, right_x - 300, y + 30, right_x - 13, y))
            rows.append('<circle cx="%d" cy="%d" r="13" fill="#0f0e0b" stroke="#6b6355" stroke-width="2"/>' % (right_x, y))
            rows.append('<circle cx="%d" cy="%d" r="5" fill="#d9cba6"/>' % (right_x, y))
            rows.append('<text x="%d" y="%d" class="dest">%s</text>' % (right_x + 26, y + 5, esc(world_of(item))))
            rows.append('<text x="%d" y="%d" class="tag">connected</text>' % (right_x + 26, y + 22))
        else:
            colour = "#a3372a" if item["decision"] == "deny" else "#8d7a4a"
            rows.append('<path d="M %d %d C %d %d, %d %d, %d %d" fill="none" stroke="%s" stroke-width="5" stroke-dasharray="%s"/>' % (
                left_x + 13, y, left_x + 220, y + 26, dead_x - 220, y + 26, dead_x - 13, y,
                colour, "1 0" if item["decision"] == "deny" else "7 6"))
            rows.append('<circle cx="%d" cy="%d" r="13" fill="#0f0e0b" stroke="%s" stroke-width="2"/>' % (dead_x, y, colour))
            rows.append('<circle cx="%d" cy="%d" r="5" fill="%s"/>' % (dead_x, y, colour))
            label = "DROPPED" if item["decision"] == "deny" else "WAITING"
            rows.append('<text x="%d" y="%d" class="rule" fill="%s">%s</text>' % (dead_x + 26, y - 1, colour, esc(item["rule"])))
            rows.append('<text x="%d" y="%d" class="tag">%s</text>' % (dead_x + 26, y + 16, label))

    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>failsafe, exchange</title>
<style>
  * { box-sizing:border-box; }
  body { margin:0; background:#141310; font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace; color:#cfc6ae; }
  .board { width:1440px; margin:0 auto; background:#1b1915; border-top:6px solid #2c2822; border-bottom:6px solid #2c2822; }
  .plate { display:flex; justify-content:space-between; align-items:baseline; padding:18px 40px 12px; border-bottom:1px solid #3a352c; }
  .plate .name { font-size:12px; letter-spacing:.4em; color:#e2d8bd; }
  .plate .meta { font-size:9.5px; letter-spacing:.18em; color:#8c8271; }
  .legend { display:flex; gap:34px; padding:12px 40px 0; font-size:9px; letter-spacing:.18em; color:#8c8271; }
  .legend i { display:inline-block; width:18px; height:3px; vertical-align:middle; margin-right:8px; }
  svg { display:block; width:1440px; height:960px; }
  .tool { font-family: ui-monospace, Menlo, monospace; font-size:12.5px; fill:#e2d8bd; letter-spacing:.04em; }
  .sub { font-family: ui-monospace, Menlo, monospace; font-size:9.5px; fill:#8c8271; }
  .dest { font-family: ui-monospace, Menlo, monospace; font-size:11px; fill:#d9cba6; }
  .rule { font-family: ui-monospace, Menlo, monospace; font-size:11px; }
  .tag { font-family: ui-monospace, Menlo, monospace; font-size:8.5px; fill:#8c8271; letter-spacing:.18em; }
  .colhead { font-family: ui-monospace, Menlo, monospace; font-size:8.5px; fill:#8c8271; letter-spacing:.24em; }
  .foot { display:flex; justify-content:space-between; padding:14px 40px 18px; border-top:1px solid #3a352c; font-size:9.5px; letter-spacing:.16em; color:#8c8271; }
</style></head>
<body><div class="board">
  <div class="plate"><span class="name">FAILSAFE EXCHANGE</span><span class="meta">SESSION %s \u00b7 OPERATOR ON DUTY \u00b7 %d LINES \u00b7 %d CONNECTED \u00b7 %d DROPPED</span></div>
  <div class="legend">
    <span><i style="background:#d9cba6"></i>CONNECTED</span>
    <span><i style="background:#a3372a"></i>DROPPED AT THE JACK</span>
    <span><i style="background:#8d7a4a"></i>WAITING FOR A SIGNATURE</span>
  </div>
  <svg viewBox="0 0 %d %d" role="img" aria-label="patch board">
    %s
    <text x="%d" y="44" class="colhead" text-anchor="end">THE AGENT</text>
    <text x="%d" y="44" class="colhead" text-anchor="middle">THE JACK</text>
    <text x="%d" y="44" class="colhead">THE WORLD</text>
    %s
  </svg>
  <div class="foot"><span>%d ALLOWED \u00b7 %d DENIED \u00b7 %d HELD</span><span>SIGNATURE %s \u00b7 LEDGER %d ENTRIES \u00b7 CHAIN %s</span></div>
</div></body></html>""" % (
        esc(data["session"]),
        len(data["decisions"]),
        data["counts"]["allowed"],
        data["counts"]["denied"],
        width,
        height,
        "\n    ".join(board),
        left_x,
        dead_x,
        right_x,
        "\n    ".join(rows),
        data["counts"]["allowed"],
        data["counts"]["denied"],
        data["counts"]["held"],
        "VALID" if data["manifest"]["signature"] == "valid" else "INVALID",
        data["ledger"]["entries"],
        "INTACT" if data["ledger"]["ok"] else "BROKEN",
    )


DIRECTIONS = [
    ("j-black-box", "J. Black box", direction_j, 1440, 650),
    ("k-exhibit", "K. Exhibit", direction_k, 1100, 1680),
    ("l-switchboard", "L. Switchboard", direction_l, 1440, 1070),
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
            "--force-device-scale-factor=1.4", "--window-size=%d,%d" % (width, height),
            "--screenshot=%s" % png_path, "file://" + html_path,
        ], check=True, capture_output=True)
        print("wrote %s" % png_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
