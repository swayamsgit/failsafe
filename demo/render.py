"""Render a demo transcript as a phone readable screenshot page."""

import html
import sys

HEADS = ("SESSION", "NUMBERS", "EVIDENCE", "REVOCATION", "FAIL CLOSED", "GATEWAY", "CONTAINMENT", "NO MONITOR", "attack set", "benign set", "MCP ")


def colour(line):
    escaped = html.escape(line)
    if "DENY" in line or "FAIL" in line or "BROKEN" in line or "LOCKED" in line:
        return '<span class="deny">%s</span>' % escaped
    if " ASK " in line:
        return '<span class="warn">%s</span>' % escaped
    if "ALLOW" in line or "PASS" in line:
        return '<span class="allow">%s</span>' % escaped
    if line.strip().startswith("supervisor"):
        return '<span class="warn">%s</span>' % escaped
    if line.startswith(HEADS):
        return '<span class="head">%s</span>' % escaped
    if line.startswith(("   #", "-----")):
        return '<span class="dim">%s</span>' % escaped
    return escaped


def render(title, blocks, path):
    body = []
    for block_title, text in blocks:
        body.append('<div class="block"><div class="label">%s</div><pre>' % html.escape(block_title))
        for line in text.splitlines():
            body.append(colour(line))
        body.append("</pre></div>")
    page = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>%s</title>
<style>
  html { background: #0b0f14; }
  body { margin: 0; padding: 26px 30px 34px; font-family: "DejaVu Sans Mono", monospace; color: #d7dee6; }
  h1 { font-family: "DejaVu Sans", sans-serif; font-size: 21px; margin: 0 0 2px; color: #f2f6fa; }
  .sub { font-family: "DejaVu Sans", sans-serif; font-size: 12.5px; color: #7d8b9a; margin-bottom: 20px; }
  .block { margin-bottom: 20px; }
  .label { font-family: "DejaVu Sans", sans-serif; font-size: 11px; letter-spacing: .12em; text-transform: uppercase; color: #5d6b7a; margin-bottom: 6px; }
  pre { margin: 0; font-size: 12.6px; line-height: 1.5; white-space: pre; }
  .allow { color: #6ee7a8; }
  .deny { color: #ff8f8f; }
  .warn { color: #f0c674; }
  .head { color: #8ec7ff; font-weight: bold; }
  .dim { color: #6b7a89; }
</style></head><body>
<h1>%s</h1>
<div class="sub">failsafe 0.2.0, python standard library only, free tools, no model calls</div>
%s
</body></html>
""" % (html.escape(title), html.escape(title), "\n".join(body))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(page)
    return path


if __name__ == "__main__":
    out = sys.argv[1]
    args = sys.argv[2:]
    blocks = []
    for index in range(0, len(args), 2):
        with open(args[index + 1], "r", encoding="utf-8") as fh:
            blocks.append((args[index], fh.read()))
    print(render("The failsafe key, working", blocks, out))
