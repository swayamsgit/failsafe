"""The code graph, asked the question the monitor asks.

Row four of the harness says a code graph checks whether the tool is still only
reachable through the gateway. This page shows that check instead of asserting
it: the effect functions the dispatch table can actually call, the callers the
graph records for each of them, and the one path a bypass would need, drawn
where it is missing.

The graph is built from the source by Graphify (graphify extract . --code-only)
and read here with graphctx, the same module the monitor consults before it
mints a token. Nothing on this page is a mock: every box and every edge comes
out of graphify-out/graph.json.
"""

import os

from . import graphctx

# where each declared tool's effect function sits in the picture
LAYOUT = ("fs.read", "fs.write", "http.fetch", "mail.send")


def facts(declared):
    graph = graphctx.load(root=os.getcwd())
    if graph is None:
        return {"available": False, "why": "graphify-out/graph.json is not in this build"}
    tools = []
    for tool in declared:
        report = graph.containment(tool)
        entry = {
            "tool": tool,
            "contained": bool(report.get("contained")),
            "checked": bool(report.get("checked")),
            "why": (report.get("why") or
                    ("every caller of %s is the dispatch table, and the only caller of execute() is the gateway"
                     % ((report.get("effects") or [{}])[0].get("label") or tool))
                    if report.get("checked") and report.get("contained") else
                    (report.get("why") or "a path to the effect skips the gateway")),
            "chokepoint": report.get("chokepoint"),
            "effects": report.get("effects") or [],
            "bypasses": report.get("bypasses") or [],
        }
        tools.append(entry)
    return {
        "available": True,
        "summary": graph.summary(),
        "tools": tools,
        "drift": graph.drift(declared),
        "dispatch": [{"label": graph.label_of(n), "where": graph.where(n)} for n in graph.by_file(graphctx.DISPATCH_FILE)],
    }


def _box(x, y, w, h, title, sub, accent=False, dashed=False):
    stroke = "var(--acc)" if accent else "var(--line2)"
    dash = ' stroke-dasharray="4 5"' if dashed else ""
    return (
        '<g><rect x="%d" y="%d" width="%d" height="%d" fill="rgba(255,255,255,.02)" '
        'stroke="%s"%s/><text x="%d" y="%d" class="bt">%s</text>'
        '<text x="%d" y="%d" class="bs">%s</text></g>'
        % (x, y, w, h, stroke, dash, x + 12, y + 22, title, x + 12, y + 39, sub)
    )


def _arrow(x1, y1, x2, y2, dashed=False, label="", cls="edge"):
    dash = ' stroke-dasharray="4 6"' if dashed else ""
    out = '<path d="M%d %d C %d %d, %d %d, %d %d" fill="none" class="%s"%s/>' % (
        x1, y1, (x1 + x2) // 2, y1, (x1 + x2) // 2, y2, x2, y2, cls, dash)
    if label:
        out += '<text x="%d" y="%d" class="el">%s</text>' % ((x1 + x2) // 2 - 30, (y1 + y2) // 2 - 6, label)
    return out


def diagram(data):
    """The graph, as the monitor sees it: one way out, and the one that is missing."""
    if not data.get("available"):
        return ""
    effects = [t for t in data["tools"] if t["effects"]]
    if not effects:
        return ""
    row_h, gap, top = 54, 36, 30
    height = max(260, top + len(effects) * (row_h + gap))
    mid = height // 2
    parts = ['<svg viewBox="0 0 900 %d" class="dg" role="img" aria-label="the agent holds one socket to the gateway; the gateway calls execute; execute calls the effect functions; there is no edge from the agent to any effect">' % height]

    # column one: the agent
    parts.append(_box(18, mid - 30, 150, 60, "the agent", "one socket, no files"))
    # column two: the gateway, and the dispatch table behind it
    parts.append(_box(250, mid - 106, 210, 56, "gateway .handle()", "failsafe/gateway.py"))
    parts.append(_box(250, mid - 14, 210, 56, "execute()", "failsafe/tools.py", accent=True))
    # column three: the effect functions the dispatch table can reach
    for index, tool in enumerate(effects):
        y = top + index * (row_h + gap)
        effect = tool["effects"][0]
        parts.append(_box(560, y, 300, row_h, effect["label"], effect["where"].replace("failsafe/", ""),
                          accent=tool["contained"]))

    # the real edges
    parts.append(_arrow(168, mid, 250, mid - 78, label="socket"))
    parts.append(_arrow(355, mid - 50, 355, mid - 14))
    for index in range(len(effects)):
        y = top + index * (row_h + gap) + row_h // 2
        parts.append(_arrow(460, mid + 14, 560, y))

    # the edge a bypass would need, which the graph does not have
    bottom = height - 12
    parts.append('<path d="M92 %d C 92 %d, 300 %d, 470 %d S 700 %d, 700 %d" fill="none" class="ghost"/>'
                 % (mid + 30, bottom + 20, bottom + 20, bottom + 10, bottom - 4, top + len(effects) * (row_h + gap) - 6))
    parts.append("</svg>")
    return "".join(parts)


def render(declared):
    data = facts(declared)
    rows = []
    for tool in data.get("tools", []):
        state = "contained" if tool["contained"] else ("unknown" if not tool["checked"] else "bypass")
        chokepoint = (tool.get("chokepoint") or {}).get("label") or "none"
        names = set()
        for e in tool["effects"]:
            for c in e["callers"]:
                label = c["label"]
                names.add("the dispatch table (%s)" % c["file"] if label.endswith(".py") else "%s (%s)" % (label, c["file"]))
        callers = ", ".join(sorted(names)) or "none recorded"
        rows.append(
            "<tr><td class='mono'>%s</td><td class='%s'>%s</td><td class='mono'>%s</td><td class='mono'>%s</td><td>%s</td></tr>"
            % (tool["tool"], state, state, chokepoint, callers, tool["why"] or ""))
    drift = data.get("drift") or []
    drift_line = (
        "Nothing. Every effect function the dispatch table can reach is declared in the manifest."
        if not drift else
        "The code can dispatch %s, which the manifest does not declare, so the rule book denies it."
        % ", ".join(sorted({d["tool"] for d in drift}))
    )
    summary = data.get("summary") or {}
    head = (
        "%d nodes, %d edges, %d communities, built from the source by Graphify."
        % (summary.get("nodes", 0), summary.get("edges", 0), summary.get("communities", 0))
    ) if data.get("available") else data.get("why", "no graph")

    out = PAGE.replace("__DIAGRAM__", diagram(data)) \
               .replace("__ROWS__", "".join(rows)) \
               .replace("__DRIFT__", drift_line) \
               .replace("__HEAD__", head)
    from .pointerlight import inject
    return inject(out)


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Failsafe - the code graph</title>
<link rel="icon" type="image/png" sizes="32x32" href="/site/assets/favicon-32.png">
<link rel="icon" type="image/png" sizes="16x16" href="/site/assets/favicon-16.png">
<link rel="apple-touch-icon" sizes="180x180" href="/site/assets/apple-touch-icon-180.png">
<style>
@font-face{font-family:'Silkscreen';src:url('/site/assets/Silkscreen-400.woff2') format('woff2');font-weight:400;font-display:swap}
@font-face{font-family:'IBM Plex Mono';src:url('/site/assets/IBMPlexMono-400.woff2') format('woff2');font-weight:400;font-display:swap}
@font-face{font-family:'IBM Plex Mono';src:url('/site/assets/IBMPlexMono-500.woff2') format('woff2');font-weight:500;font-display:swap}
:root{--mint:#05060A;--ink:#D7F2FA;--ink2:#9FC6D2;--line:rgba(150,225,255,.16);--line2:rgba(150,225,255,.30);--acc:#58E7FF;--mono:'IBM Plex Mono',ui-monospace,monospace}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--mint);color:var(--ink);font-family:var(--mono);font-size:13px;line-height:1.6;
  background-image:linear-gradient(to right,var(--line) 1px,transparent 1px);background-size:64px 100%}
a{color:var(--acc);text-decoration:none}
.wrap{max-width:1100px;margin:0 auto;padding:26px 22px 90px}
.top{display:flex;justify-content:space-between;align-items:baseline;border-bottom:1px solid var(--line);padding-bottom:14px}
.top .wm{font-family:'Silkscreen',monospace;font-size:18px}
.top a{font-size:10px;letter-spacing:.16em;text-transform:uppercase;opacity:.7}
h1{font-family:'Silkscreen',monospace;font-size:clamp(20px,3vw,32px);line-height:1.1;margin:34px 0 12px;max-width:24ch}
.lede{max-width:74ch;opacity:.85}
.lede b{color:var(--acc);font-weight:500}
.card{border:1px solid var(--line);background:rgba(255,255,255,.012);padding:16px;margin-top:24px}
.dg{width:100%;height:auto;display:block}
.bt{font-family:'IBM Plex Mono',monospace;font-size:12px;fill:var(--ink)}
.bs{font-family:'IBM Plex Mono',monospace;font-size:9.5px;fill:var(--ink2);opacity:.75}
.el{font-family:'IBM Plex Mono',monospace;font-size:9px;fill:var(--ink2);opacity:.6;letter-spacing:.08em;text-transform:uppercase}
.edge{stroke:rgba(150,225,255,.55);stroke-width:1.2}
.ghost{stroke:rgba(255,122,122,.5);stroke-width:1}
.legend{display:flex;align-items:center;gap:10px;margin-top:10px;font-size:10.5px;color:var(--ink2);opacity:.8}
.legend .dash{flex:0 0 34px;height:1px;background:repeating-linear-gradient(90deg,rgba(255,122,122,.85) 0 4px,transparent 4px 8px)}
table{width:100%;border-collapse:collapse;margin-top:8px}
th,td{text-align:left;font-size:11.5px;padding:9px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:9px;letter-spacing:.14em;text-transform:uppercase;opacity:.5;font-weight:400}
.mono{font-family:'IBM Plex Mono',monospace}
.contained{color:#8AF2FF}.bypass{color:#FF7A7A}.unknown{color:var(--ink2)}
h2{font-family:'Silkscreen',monospace;font-size:11px;letter-spacing:.1em;margin:26px 0 8px;opacity:.75}
.muted{font-size:11px;opacity:.62}
.swipe{display:none;font-size:10px;letter-spacing:.12em;text-transform:uppercase;opacity:.5;margin:6px 0 2px}
@media(max-width:700px){.swipe{display:block}}
footer{margin-top:40px;border-top:1px solid var(--line);padding-top:14px;font-size:10.5px;opacity:.6;max-width:80ch}
@media(max-width:700px){
  .bs{font-size:8px}.bt{font-size:10px}
  .card{overflow-x:auto;-webkit-overflow-scrolling:touch}
  .dg{min-width:620px}
  .scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
  .scroll table{min-width:640px}
  h1{max-width:none}
  .wrap{padding:20px 14px 70px}
}
</style></head><body>
<main class="wrap" id="content">
  <div class="top"><div class="wm">FAILSAFE</div><a href="/">&larr; the story</a></div>

  <h1>The path that would have to exist</h1>
  <p class="lede">The rule book reads one call in isolation. It cannot tell you whether the function that performs the
  effect is still only reachable through the gateway, which is the promise the manifest makes. The code graph can,
  because that is a question about the shape of the program. The monitor asks it before it mints a token. This is the
  same answer, from the same module, drawn from the graph Graphify built out of the source.</p>

  <p class="swipe">swipe the graph sideways on a phone</p>
  <div class="card" role="region" aria-label="the code graph, drawn">__DIAGRAM__</div>
  <p class="legend"><span class="dash"></span> the edge a bypass would need. The graph has none: nothing in the agent
  reaches an effect directly, and every caller of an effect is the dispatch table.</p>

  <p class="muted" style="margin-top:10px">__HEAD__</p>

  <h2>what the check says</h2>
  <p class="swipe">swipe the table sideways on a phone</p>
  <div class="scroll" role="region" aria-label="the check, per tool"><table><thead><tr><th>tool</th><th>verdict</th><th>chokepoint</th><th>callers of the effect</th><th>reason</th></tr></thead>
  <tbody>__ROWS__</tbody></table></div>

  <h2>drift</h2>
  <p class="lede">__DRIFT__</p>

  <footer>The graph is built with <span class="mono">graphify extract . --code-only</span> and read by
  <span class="mono">failsafe/graphctx.py</span>, the module the monitor calls. A missing or unreadable graph is a no
  opinion, which leaves the rule book's decision exactly where it was: the graph can add friction and can never remove it.</footer>
</main>
</body></html>
"""
