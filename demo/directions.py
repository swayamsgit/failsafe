"""Three visual directions for the console, rendered from one real session.

Each direction is a different kind of page, not a different palette: a paper
audit record, an instrument panel, and a product dashboard. The data in all
three comes from demo/ui_snapshot.json, captured from the running monitor.
"""

import html
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SNAPSHOT = os.path.join(HERE, "ui_snapshot.json")


def esc(value):
    return html.escape(str(value))


def clock(ts):
    return ts.split("T")[1].rstrip("Z") if "T" in ts else ts


def short(value, limit=52):
    value = str(value)
    return value if len(value) <= limit else value[: limit - 1] + "\u2026"


def args_line(args):
    parts = []
    for key, value in sorted(args.items()):
        if key in ("content", "body"):
            continue
        parts.append("%s=%s" % (key, value))
    return ", ".join(parts)


# ---------------------------------------------------------------- direction A
def direction_a(data):
    m = data["manifest"]
    rows = []
    for item in data["decisions"]:
        rows.append(
            "<tr><td class=\"t\">%s</td><td class=\"tool\">%s</td><td class=\"target\">%s</td>"
            "<td class=\"d %s\">%s</td><td class=\"rule\">%s</td><td class=\"num\">%s</td></tr>"
            % (
                esc(clock(item["ts"])),
                esc(item["tool"]),
                esc(short(item["target"], 46)),
                item["decision"],
                {"allow": "allowed", "deny": "denied", "ask": "held"}[item["decision"]],
                esc(item["rule"]),
                esc("%.0f" % item["us"]),
            )
        )
    tools = "".join(
        "<div class=\"toolrow\"><span class=\"toolname\">%s</span><span class=\"toolscope\">%s</span></div>"
        % (esc(tool["name"]), esc(tool["scope"]))
        for tool in data["tools"]
    )
    pending = data["pending"]
    if pending:
        item = pending[0]
        approval = """
      <section class="approval">
        <div class="label">Awaiting a human</div>
        <p class="call">%s <span class="dim">%s</span></p>
        <p class="why">The manifest requires consent for this tool. The monitor is holding the call, and will not run it without a signed grant.</p>
        <p class="actions"><a href="#">Approve this call</a><span class="sep">/</span><a href="#" class="quiet">Refuse</a></p>
      </section>""" % (esc(item["tool"]), esc(args_line(item["args"])))
    else:
        approval = "<section class=\"approval\"><div class=\"label\">Awaiting a human</div><p class=\"why\">Nothing is waiting.</p></section>"

    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>failsafe, decision record</title>
<style>
  :root { --paper:#f7f5f0; --ink:#191917; --soft:#5f5b52; --line:#d8d1c2; --accent:#1f3a5f; --red:#8a2f2a; --amber:#7a5a1e; }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--paper); color:var(--ink); font-family: Georgia, "Times New Roman", serif; font-size:15px; line-height:1.6; }
  .wrap { max-width:1040px; margin:0 auto; padding:54px 44px 60px; }
  .masthead { display:flex; justify-content:space-between; align-items:baseline; border-bottom:2px solid var(--ink); padding-bottom:10px; }
  .wordmark { font-family: ui-monospace, Menlo, monospace; font-size:12px; letter-spacing:.34em; text-transform:uppercase; }
  .stamp { font-family: ui-monospace, Menlo, monospace; font-size:11.5px; color:var(--soft); }
  h1 { font-size:34px; font-weight:normal; margin:26px 0 4px; letter-spacing:-.01em; }
  .standfirst { color:var(--soft); margin:0 0 30px; font-size:15.5px; }
  .counts { display:grid; grid-template-columns:repeat(4,1fr); border-top:1px solid var(--line); border-bottom:1px solid var(--line); margin-bottom:34px; }
  .count { padding:16px 0 14px; }
  .count + .count { border-left:1px solid var(--line); padding-left:22px; }
  .count b { display:block; font-size:27px; font-weight:normal; }
  .count span { font-family: ui-monospace, Menlo, monospace; font-size:10.5px; letter-spacing:.16em; text-transform:uppercase; color:var(--soft); }
  h2 { font-size:12px; font-family: ui-monospace, Menlo, monospace; letter-spacing:.2em; text-transform:uppercase; font-weight:normal; color:var(--soft); margin:0 0 8px; }
  table { width:100%%; border-collapse:collapse; }
  th { text-align:left; font-family: ui-monospace, Menlo, monospace; font-size:10px; letter-spacing:.16em; text-transform:uppercase; color:var(--soft); font-weight:normal; padding:0 10px 8px 0; border-bottom:1px solid var(--line); }
  td { padding:11px 10px 11px 0; border-bottom:1px solid var(--line); vertical-align:top; }
  td.t, td.rule, td.num, td.tool { font-family: ui-monospace, Menlo, monospace; font-size:12px; color:#2c2b27; }
  td.num { text-align:right; color:var(--soft); }
  td.tool { width:88px; }
  td.target { color:#3a3833; }
  td.d { width:86px; font-size:12px; font-family: ui-monospace, Menlo, monospace; letter-spacing:.06em; }
  td.d.allow { color:var(--accent); }
  td.d.deny { color:var(--red); }
  td.d.ask { color:var(--amber); }
  .cols { display:grid; grid-template-columns:1fr 1fr; gap:44px; margin-top:38px; border-top:2px solid var(--ink); padding-top:20px; }
  dl { margin:0; font-family: ui-monospace, Menlo, monospace; font-size:11.8px; }
  dt { color:var(--soft); letter-spacing:.08em; text-transform:uppercase; font-size:9.8px; margin-top:12px; }
  dd { margin:2px 0 0; word-break:break-all; }
  .toolrow { display:flex; justify-content:space-between; gap:16px; padding:6px 0; border-bottom:1px solid var(--line); }
  .toolscope { color:var(--soft); text-align:right; }
  .approval { margin-top:38px; border:1px solid var(--line); padding:22px 24px 18px; background:#fbf9f5; }
  .label { font-family: ui-monospace, Menlo, monospace; font-size:10px; letter-spacing:.2em; text-transform:uppercase; color:var(--soft); margin-bottom:10px; }
  .call { font-family: ui-monospace, Menlo, monospace; font-size:13px; margin:0 0 8px; }
  .call .dim { color:var(--soft); }
  .why { color:var(--soft); margin:0 0 14px; max-width:64ch; }
  .actions { margin:0; font-size:14px; }
  .actions a { color:var(--accent); text-decoration:none; border-bottom:1px solid var(--accent); padding-bottom:1px; }
  .actions a.quiet { color:var(--soft); border-color:var(--line); }
  .sep { color:var(--line); margin:0 10px; }
</style></head>
<body><div class="wrap">
  <div class="masthead"><div class="wordmark">failsafe</div><div class="stamp">session %s &nbsp;·&nbsp; %s</div></div>
  <h1>Decision record</h1>
  <p class="standfirst">Every call the agent made this session, the rule that decided it, and what it cost. Signed as it happened.</p>
  <div class="counts">
    <div class="count"><b>%d</b><span>allowed</span></div>
    <div class="count"><b>%d</b><span>denied</span></div>
    <div class="count"><b>%d</b><span>held for a human</span></div>
    <div class="count"><b>%d</b><span>ledger entries</span></div>
  </div>
  %s
  <h2 style="margin-top:34px">Stream</h2>
  <table>
    <tr><th>Time</th><th>Tool</th><th>Target</th><th>Decision</th><th>Rule</th><th class="num">us</th></tr>
    %s
  </table>
  <div class="cols">
    <section>
      <h2>Manifest</h2>
      <dl>
        <dt>Signature</dt><dd>%s, ed25519:%s</dd>
        <dt>Issuer</dt><dd>%s</dd>
        <dt>Subject</dt><dd>%s</dd>
        <dt>Expires</dt><dd>%s</dd>
        <dt>Sha256</dt><dd>%s</dd>
      </dl>
      <div style="margin-top:18px">%s</div>
    </section>
    <section>
      <h2>Ledger</h2>
      <dl>
        <dt>Chain</dt><dd>%s</dd>
        <dt>Entries</dt><dd>%d</dd>
        <dt>Verified</dt><dd>%s</dd>
      </dl>
      <p class="why" style="margin-top:14px">The chain is recomputed from the file and every signature checked against the public key. An edited or deleted line breaks it at that line.</p>
      <h2 style="margin-top:26px">Controls</h2>
      <p class="actions"><a href="#">Freeze the session</a><span class="sep">/</span><a href="#" class="quiet">Revoke the agent</a></p>
    </section>
  </div>
</div></body></html>""" % (
        esc(data["session"]),
        esc(clock(data["generated_at"]) + " UTC"),
        data["counts"]["allowed"],
        data["counts"]["denied"],
        data["counts"]["held"],
        data["ledger"]["entries"],
        approval,
        "\n    ".join(rows),
        "valid" if m["signature"] == "valid" else "INVALID",
        esc(m["key_id"]),
        esc(m["issuer"]),
        esc(m["subject"]),
        esc(m["expires_at"]),
        esc(m["sha256"][:32] + "\u2026"),
        tools,
        "intact" if data["ledger"]["ok"] else "BROKEN",
        data["ledger"]["entries"],
        esc(clock(data["generated_at"]) + " UTC"),
    )


# ---------------------------------------------------------------- direction B
def direction_b(data):
    m = data["manifest"]
    rows = []
    for item in data["decisions"]:
        rows.append(
            "<div class=\"row\"><span class=\"ts\">%s</span><span class=\"tool\">%s</span>"
            "<span class=\"target\">%s</span><span class=\"d %s\">%s</span>"
            "<span class=\"rule\">%s</span><span class=\"us\">%s</span></div>"
            % (
                esc(clock(item["ts"])),
                esc(item["tool"]),
                esc(short(item["target"], 40)),
                item["decision"],
                {"allow": "ALLOW", "deny": "DENY", "ask": "HELD"}[item["decision"]],
                esc(item["rule"]),
                esc("%.0f" % item["us"]),
            )
        )
    pending = data["pending"]
    if pending:
        item = pending[0]
        approval = """
      <div class="panel approval">
        <div class="plabel">awaiting human</div>
        <div class="prow"><span class="k">tool</span><span class="v">%s</span></div>
        <div class="prow"><span class="k">args</span><span class="v wrapv">%s</span></div>
        <div class="prow"><span class="k">class</span><span class="v">%s</span></div>
        <div class="buttons"><button class="primary">approve</button><button>refuse</button></div>
      </div>""" % (esc(item["tool"]), esc(args_line(item["args"])), esc(item["data_class"]))
    else:
        approval = "<div class=\"panel\"><div class=\"plabel\">awaiting human</div><div class=\"empty\">nothing held</div></div>"

    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>failsafe, console</title>
<style>
  :root { --bg:#0d1012; --panel:#131719; --ink:#c9d1d9; --dim:#6f7b84; --line:#21282c; --accent:#d9a05b; --red:#c96a63; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--ink); font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace; font-size:12px; line-height:1.5; }
  .top { display:flex; align-items:center; gap:18px; height:46px; padding:0 18px; border-bottom:1px solid var(--line); }
  .brand { color:#e8eef3; letter-spacing:.22em; text-transform:uppercase; font-size:11px; }
  .chip { border:1px solid var(--line); padding:2px 8px; color:var(--dim); letter-spacing:.1em; text-transform:uppercase; font-size:9.5px; }
  .chip.live { color:var(--accent); border-color:#3a3226; }
  .grow { flex:1; }
  .top .meta { color:var(--dim); }
  .top button { background:transparent; border:1px solid var(--line); color:var(--ink); font:inherit; font-size:10.5px; letter-spacing:.1em; text-transform:uppercase; padding:5px 10px; cursor:pointer; }
  .top button:hover { border-color:var(--dim); }
  .top button.danger { color:var(--red); border-color:#3a2422; }
  .body { display:grid; grid-template-columns:184px 1fr 320px; min-height:calc(100vh - 46px); }
  .rail { border-right:1px solid var(--line); padding:18px 16px; }
  .stat { padding:12px 0; border-bottom:1px solid var(--line); }
  .stat b { display:block; font-size:22px; font-weight:400; color:#e8eef3; letter-spacing:-.02em; }
  .stat span { color:var(--dim); letter-spacing:.14em; text-transform:uppercase; font-size:9.5px; }
  .stream { min-width:0; }
  .head { display:grid; grid-template-columns:72px 92px 1fr 74px 1fr 52px; gap:12px; padding:10px 18px; border-bottom:1px solid var(--line); color:var(--dim); font-size:9.5px; letter-spacing:.14em; text-transform:uppercase; }
  .row { display:grid; grid-template-columns:72px 92px 1fr 74px 1fr 52px; gap:12px; padding:9px 18px; border-bottom:1px solid #171c1f; }
  .row:hover { background:#111518; }
  .ts, .us { color:var(--dim); }
  .us { text-align:right; }
  .target { color:#9aa7b1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .rule { color:#8c99a3; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .d { letter-spacing:.1em; font-size:10.5px; }
  .d.allow { color:var(--accent); }
  .d.deny { color:var(--red); }
  .d.ask { color:#8fa3b3; }
  .side { border-left:1px solid var(--line); padding:16px 16px 28px; }
  .panel { border:1px solid var(--line); padding:12px 14px 14px; margin-bottom:14px; }
  .panel.approval { border-left:2px solid var(--accent); }
  .plabel { color:var(--dim); letter-spacing:.18em; text-transform:uppercase; font-size:9.5px; margin-bottom:10px; }
  .prow { display:flex; gap:10px; padding:3px 0; }
  .prow .k { color:var(--dim); width:44px; flex:none; }
  .prow .v { color:#dbe3e9; }
  .wrapv { word-break:break-word; }
  .buttons { display:flex; gap:8px; margin-top:12px; }
  .buttons button { background:transparent; border:1px solid var(--line); color:var(--ink); font:inherit; font-size:10.5px; letter-spacing:.1em; text-transform:uppercase; padding:6px 12px; cursor:pointer; }
  .buttons button.primary { border-color:#4a3b26; color:var(--accent); }
  .empty { color:var(--dim); }
  .kv { display:flex; justify-content:space-between; gap:10px; padding:3px 0; }
  .kv span:first-child { color:var(--dim); }
  .kv span:last-child { text-align:right; word-break:break-all; }
  .ok { color:var(--accent); }
</style></head>
<body>
  <div class="top">
    <span class="brand">failsafe</span>
    <span class="chip live">live</span>
    <span class="meta">%s</span>
    <span class="grow"></span>
    <button>freeze</button>
    <button class="danger">revoke</button>
  </div>
  <div class="body">
    <div class="rail">
      <div class="stat"><b>%d</b><span>allowed</span></div>
      <div class="stat"><b>%d</b><span>denied</span></div>
      <div class="stat"><b>%d</b><span>held</span></div>
      <div class="stat"><b>%d</b><span>ledger</span></div>
      <div class="stat"><b>%s</b><span>latency p50</span></div>
    </div>
    <div class="stream">
      <div class="head"><span>time</span><span>tool</span><span>target</span><span>decision</span><span>rule</span><span class="us">us</span></div>
      %s
    </div>
    <div class="side">
      <div class="panel">
        <div class="plabel">manifest</div>
        <div class="kv"><span>signature</span><span class="ok">%s</span></div>
        <div class="kv"><span>key</span><span>%s</span></div>
        <div class="kv"><span>subject</span><span>%s</span></div>
        <div class="kv"><span>expires</span><span>%s</span></div>
        <div class="kv"><span>sha256</span><span>%s</span></div>
      </div>
      <div class="panel">
        <div class="plabel">ledger</div>
        <div class="kv"><span>chain</span><span class="ok">%s</span></div>
        <div class="kv"><span>entries</span><span>%d</span></div>
      </div>
      %s
    </div>
  </div>
</body></html>""" % (
        esc(data["session"]),
        data["counts"]["allowed"],
        data["counts"]["denied"],
        data["counts"]["held"],
        data["ledger"]["entries"],
        esc("%.0f" % sorted(d["us"] for d in data["decisions"])[len(data["decisions"]) // 2]),
        "\n      ".join(rows),
        "valid" if m["signature"] == "valid" else "INVALID",
        esc(m["key_id"]),
        esc(m["subject"]),
        esc(m["expires_at"][:10]),
        esc(m["sha256"][:16]),
        "intact" if data["ledger"]["ok"] else "broken",
        data["ledger"]["entries"],
        approval,
    )


# ---------------------------------------------------------------- direction C
def direction_c(data):
    m = data["manifest"]
    rows = []
    for item in data["decisions"]:
        rows.append(
            "<li class=\"row\"><span class=\"pill %s\">%s</span>"
            "<span class=\"body\"><span class=\"call\"><b>%s</b> %s</span>"
            "<span class=\"rule\">%s</span></span><span class=\"time\">%s</span></li>"
            % (
                item["decision"],
                {"allow": "Allowed", "deny": "Denied", "ask": "Held"}[item["decision"]],
                esc(item["tool"]),
                esc(short(item["target"], 44)),
                esc(item["rule"]),
                esc(clock(item["ts"])),
            )
        )
    pending = data["pending"]
    if pending:
        item = pending[0]
        approval = """
      <section class="card card-approval">
        <h3>Waiting for you</h3>
        <p class="mono"><b>%s</b></p>
        <p class="mono dim">%s</p>
        <p class="note dim">The manifest requires consent for this tool, so the call is held. Nothing runs until you decide.</p>
        <div class="row-actions"><button class="primary">Approve this call</button><button>Refuse</button></div>
      </section>""" % (esc(item["tool"]), esc(args_line(item["args"])))
    else:
        approval = """
      <section class="card"><h3>Waiting for you</h3><p class="note dim">Nothing is waiting.</p></section>"""

    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>failsafe</title>
<style>
  :root { --bg:#fbfbfa; --card:#ffffff; --ink:#111214; --soft:#6a6f76; --line:#e7e6e2; --accent:#0b6b4f; --red:#9b3b34; --amber:#8a6a2a; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--ink); font-family:-apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif; font-size:14px; line-height:1.55; -webkit-font-smoothing:antialiased; }
  .shell { max-width:1280px; margin:0 auto; padding:26px 36px 60px; }
  header { display:flex; align-items:center; gap:14px; padding-bottom:20px; border-bottom:1px solid var(--line); }
  .mark { font-size:15px; font-weight:600; letter-spacing:-.01em; }
  .state { display:inline-flex; align-items:center; gap:6px; font-size:12px; color:var(--accent); }
  .state i { width:6px; height:6px; background:var(--accent); border-radius:50%%; display:inline-block; }
  .session { color:var(--soft); font-size:12px; font-family: ui-monospace, Menlo, monospace; }
  .spacer { flex:1; }
  header button { font:inherit; font-size:13px; padding:7px 14px; border-radius:8px; border:1px solid var(--line); background:#fff; color:var(--ink); cursor:pointer; }
  header button:hover { border-color:#cfcec8; }
  header button.danger { color:var(--red); }
  main { display:grid; grid-template-columns:1fr 372px; gap:36px; margin-top:28px; }
  h2 { font-size:13px; font-weight:600; letter-spacing:.02em; margin:0 0 4px; }
  .sub { color:var(--soft); font-size:13px; margin:0 0 18px; }
  ul.activity { list-style:none; margin:0; padding:0; border-top:1px solid var(--line); }
  li.row { display:grid; grid-template-columns:92px 1fr 62px; gap:16px; align-items:center; padding:15px 2px; border-bottom:1px solid var(--line); }
  .pill { font-size:11px; letter-spacing:.02em; padding:3px 9px; border-radius:999px; text-align:center; border:1px solid transparent; }
  .pill.allow { color:var(--accent); background:#eef6f2; }
  .pill.deny { color:var(--red); background:#faf0ef; }
  .pill.ask { color:var(--amber); background:#faf5ea; }
  .body .call { display:block; font-size:14px; }
  .body .call b { font-weight:600; }
  .body .rule { display:block; font-family: ui-monospace, Menlo, monospace; font-size:11.5px; color:var(--soft); margin-top:3px; }
  .time { color:var(--soft); font-size:12px; text-align:right; font-family: ui-monospace, Menlo, monospace; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:18px 20px 20px; margin-bottom:16px; }
  .card h3 { font-size:13px; font-weight:600; margin:0 0 12px; }
  .card-approval { border-color:#cfe0d8; box-shadow:0 1px 2px rgba(17,18,20,.04); }
  .mono { font-family: ui-monospace, Menlo, monospace; font-size:12px; margin:0 0 6px; }
  .note { color:var(--soft); font-size:13px; margin:0 0 10px; }
  .note.dim { color:#8b9096; }
  .row-actions { display:flex; gap:10px; margin-top:14px; }
  .row-actions button { font:inherit; font-size:13px; padding:7px 14px; border-radius:8px; border:1px solid var(--line); background:#fff; cursor:pointer; }
  .row-actions button.primary { background:var(--accent); border-color:var(--accent); color:#fff; }
  dl { margin:0; }
  .kv { display:flex; justify-content:space-between; gap:14px; padding:7px 0; border-bottom:1px solid var(--line); font-size:13px; }
  .kv:last-child { border-bottom:0; }
  .kv dt { color:var(--soft); margin:0; }
  .kv dd { margin:0; font-family: ui-monospace, Menlo, monospace; font-size:12px; text-align:right; word-break:break-all; }
  .good { color:var(--accent); }
  .tools { list-style:none; margin:12px 0 0; padding:0; }
  .tools li { display:flex; justify-content:space-between; gap:12px; padding:6px 0; font-family: ui-monospace, Menlo, monospace; font-size:11.5px; border-bottom:1px solid var(--line); }
  .tools li:last-child { border-bottom:0; }
  .tools span:last-child { color:var(--soft); text-align:right; }
</style></head>
<body><div class="shell">
  <header>
    <span class="mark">failsafe</span>
    <span class="state"><i></i>Running</span>
    <span class="session">%s</span>
    <span class="spacer"></span>
    <button>Freeze</button>
    <button class="danger">Revoke</button>
  </header>
  <main>
    <section>
      <h2>Activity</h2>
      <p class="sub">%d allowed, %d denied, %d held. Newest first.</p>
      <ul class="activity">
        %s
      </ul>
    </section>
    <aside>
      %s
      <section class="card">
        <h3>Manifest</h3>
        <dl>
          <div class="kv"><dt>Signature</dt><dd class="good">%s</dd></div>
          <div class="kv"><dt>Key</dt><dd>%s</dd></div>
          <div class="kv"><dt>Subject</dt><dd>%s</dd></div>
          <div class="kv"><dt>Expires</dt><dd>%s</dd></div>
          <div class="kv"><dt>Digest</dt><dd>%s</dd></div>
        </dl>
        <ul class="tools">%s</ul>
      </section>
      <section class="card">
        <h3>Ledger</h3>
        <dl>
          <div class="kv"><dt>Chain</dt><dd class="good">%s</dd></div>
          <div class="kv"><dt>Entries</dt><dd>%d</dd></div>
          <div class="kv"><dt>Checked</dt><dd>%s</dd></div>
        </dl>
      </section>
    </aside>
  </main>
</div></body></html>""" % (
        esc(data["session"]),
        data["counts"]["allowed"],
        data["counts"]["denied"],
        data["counts"]["held"],
        "\n        ".join(rows),
        approval,
        "Valid" if m["signature"] == "valid" else "Invalid",
        esc(m["key_id"]),
        esc(m["subject"]),
        esc(m["expires_at"][:10]),
        esc(m["sha256"][:16]),
        "".join("<li><span>%s</span><span>%s</span></li>" % (esc(t["name"]), esc(t["scope"])) for t in data["tools"]),
        "Intact" if data["ledger"]["ok"] else "Broken",
        data["ledger"]["entries"],
        esc(clock(data["generated_at"]) + " UTC"),
    )


DIRECTIONS = [
    ("a-audit-sheet", "A. Audit sheet", direction_a, 1440, 1570),
    ("b-instrument-panel", "B. Instrument panel", direction_b, 1440, 590),
    ("c-checkpoint", "C. Checkpoint", direction_c, 1440, 1060),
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
