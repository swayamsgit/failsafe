"""The landing page: the story first, the console behind it.

The copy lives in copy.json next to this file, so the words can be replaced
without touching the layout. Nothing here invents a quotation: the quotes list
is empty until someone with the sources supplies it, and the section is left out
entirely when it is empty.
"""

import html
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def load(path=None):
    with open(path or os.path.join(HERE, "copy.json"), "r", encoding="utf-8") as fh:
        return json.load(fh)


def _esc(value):
    return html.escape(str(value or ""), quote=True)


def render(copy=None):
    """The page as designed: erasure's structure, our content, served as is."""
    page = os.path.join(HERE, "index.html")
    if os.path.exists(page):
        with open(page, "r", encoding="utf-8") as fh:
            from ..pointerlight import inject
            from . import console_copy
            body = fh.read().replace("<!--CONSOLE-COPY-->", console_copy.section_html())
            return inject(body)
    copy = copy or load()
    sections = []
    for section in copy.get("sections") or []:
        paras = "".join("<p>%s</p>" % _esc(p) for p in section.get("body") or [])
        sections.append(
            '<section class="beat"><div class="num">%s</div><div class="prose"><h2>%s</h2>%s</div></section>'
            % (_esc(section.get("n")), _esc(section.get("title")), paras))
    quotes = []
    for quote in copy.get("quotes") or []:
        quotes.append(
            '<figure class="pull"><blockquote>%s</blockquote><figcaption>%s</figcaption></figure>'
            % (_esc(quote.get("text")), _esc(quote.get("who"))))
    quote_block = ('<section class="beat"><div class="num">—</div><div class="prose quotes">%s</div></section>'
                   % "".join(quotes)) if quotes else ""
    proof = "".join('<div class="stat"><div class="n">%s</div><div class="l">%s</div></div>'
                    % (_esc(s.get("n")), _esc(s.get("l"))) for s in copy.get("proof") or [])
    cta = copy.get("cta") or {}
    out = TEMPLATE.format(
        kicker=_esc(copy.get("kicker")),
        headline=_esc(copy.get("headline")),
        standfirst=_esc(copy.get("standfirst")),
        quotes=quote_block,
        sections="".join(sections),
        proof=proof,
        cta_label=_esc(cta.get("label")),
        cta_href=_esc(cta.get("href") or "/console"),
        cta_note=_esc(cta.get("note")),
    )
    from ..pointerlight import inject
    return inject(out)


TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>failsafe</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root{{--bg:#070c12;--fg:#e8eef5;--dim:#8fa3b8;--line:#1a2635;--hot:#ffb84d}}
*{{margin:0;padding:0;box-sizing:border-box}}
body{{background:var(--bg);color:var(--fg);font:17px/1.72 -apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased}}
.wrap{{max-width:920px;margin:0 auto;padding:64px 28px 120px}}
.kicker{{font-size:12px;letter-spacing:.34em;text-transform:uppercase;color:var(--dim)}}
.mark{{font-size:13px;letter-spacing:.46em;color:var(--dim);margin-bottom:56px}}
h1{{font-size:54px;line-height:1.1;letter-spacing:-.015em;font-weight:600;margin:18px 0 24px;max-width:19ch}}
.stand{{font-size:20px;line-height:1.66;color:#c3d2e0;max-width:60ch}}
.cta{{display:inline-flex;align-items:center;gap:12px;margin-top:38px;padding:14px 26px;border:1px solid var(--fg);color:var(--fg);text-decoration:none;font-size:13px;letter-spacing:.2em;text-transform:uppercase}}
.cta:hover{{background:var(--fg);color:var(--bg)}}
.cta-note{{margin-top:14px;font-size:14px;color:var(--dim)}}
hr.sep{{border:0;border-top:1px solid var(--line);margin:74px 0 0}}
.beat{{display:grid;grid-template-columns:88px 1fr;gap:28px;padding:44px 0;border-bottom:1px solid var(--line)}}
.beat .num{{font-size:12px;letter-spacing:.22em;color:var(--dim);padding-top:9px}}
.prose h2{{font-size:26px;line-height:1.3;font-weight:600;margin-bottom:16px;letter-spacing:-.01em}}
.prose p{{color:#bccbda;max-width:64ch;margin-bottom:16px}}
.prose p:last-child{{margin-bottom:0}}
.quotes{{display:flex;flex-direction:column;gap:34px}}
.pull blockquote{{font-family:"Iowan Old Style",Georgia,serif;font-size:27px;line-height:1.5;color:#eef4fa;max-width:30ch}}
.pull figcaption{{margin-top:12px;font-size:13px;letter-spacing:.16em;text-transform:uppercase;color:var(--dim)}}
.stats{{display:grid;grid-template-columns:repeat(4,1fr);gap:24px;padding:52px 0;border-bottom:1px solid var(--line)}}
.stat .n{{font-size:30px;font-variant-numeric:tabular-nums;letter-spacing:-.01em}}
.stat .l{{font-size:12.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--dim);margin-top:6px}}
.foot{{display:flex;justify-content:space-between;gap:24px;margin-top:64px;font-size:13.5px;color:var(--dim)}}
.foot a{{color:var(--dim)}}
@media (max-width:720px){{h1{{font-size:36px}}.beat{{grid-template-columns:1fr;gap:8px}}.stats{{grid-template-columns:repeat(2,1fr)}}}}
</style></head><body><div class="wrap">
<div class="mark">FAILSAFE</div>
<div class="kicker">{kicker}</div>
<h1>{headline}</h1>
<p class="stand">{standfirst}</p>
<a class="cta" href="{cta_href}">{cta_label}</a>
<div class="cta-note">{cta_note}</div>
<hr class="sep">
{quotes}
{sections}
<div class="stats">{proof}</div>
<div class="foot"><span>Failsafe · a signed capability manifest, and a monitor that enforces it from outside the agent.</span>
<span><a href="https://github.com/swayamsgit/failsafe">source</a> · <a href="{cta_href}">console</a></span></div>
</div></body></html>"""
