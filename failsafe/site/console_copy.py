"""The console in plain words.

One definition, one legend, one list of states, written once and used by both
the home page and the console itself, so the two cannot drift apart. A judge
who never clicks through and a judge who lands on the console read the same
sentences.
"""

DEFINITION = (
    "The console is the surface where a person stands in for the agent's judgement. "
    "One call arrives at a time, and it is allowed, held for you, or jammed. "
    "Everything on the screen exists so that decision can be checked: by you as you make it, "
    "and by a stranger afterwards."
)

LEGEND = [
    ("THE KEY",
     "The agent's whole capability, drawn as one key. It turns when a call is allowed and jams when it is refused."),
    ("THE TOKEN",
     "One call, one token. Minted while the call waits, spent when you sign it, and it cannot be used again."),
    ("THE BOUNDARY",
     "The plane every effect has to cross. Open while nothing is waiting, shut the moment a call needs a person."),
    ("THE CLASSIFIER",
     "A model trained on attacks reads the call and the session, and says how closely to look: low, elevated or high. "
     "It can hold a call. It can never release one."),
    ("THE LEDGER CHAIN",
     "One block per decision, each carrying the hash of the block before it, so the record can be checked without trusting us."),
]

STATES = [
    ("ALLOWED", "The rule book said yes. The key turns, the boundary is open, and the call goes through."),
    ("HELD", "Nothing happens until a person answers. The token is minted, the boundary is shut, and the clock runs."),
    ("JAMMED", "The rule book said no, or the person refused. The key jams, and the refusal is in the ledger."),
]


def _esc(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def section_html():
    """The band on the home page, in the page's own classes."""
    legend = "".join(
        '<div class="lg"><b>%s</b><span>%s</span></div>' % (_esc(k), _esc(v)) for k, v in LEGEND)
    states = "".join(
        '<div class="lg"><b>%s</b><span>%s</span></div>' % (_esc(k), _esc(v)) for k, v in STATES)
    return (
        '<section class="band" id="console-def" data-n="06" role="region" aria-label="The console">'
        '<div class="grid-bg"></div>'
        '<div class="wrap"><div class="cnr"><i></i><i></i><i></i><i></i></div>'
        '<div class="duo"><div class="duo-t">'
        '<div class="eyebrow">06</div>'
        '<h2>The console</h2>'
        '<p class="lede">%s</p>'
        '</div>'
        '<figure class="fig"><img src="/site/img/ch/operator.webp" width="720" height="960" '
        'alt="A person at the console, pen in hand, about to decide." loading="lazy" decoding="async"></figure>'
        '</div>'
        '<div class="legend">%s</div>'
        '<div class="sub-hd">The three states a call can be in</div>'
        '<div class="legend states">%s</div>'
        '<p class="goto"><a href="/demo">Open the console &rarr;</a></p>'
        '</div></section>' % (_esc(DEFINITION), legend, states))


def overlay_html():
    """The same words, over the console, before a visitor meets the objects."""
    legend = "".join(
        '<div class="lg"><b>%s</b><span>%s</span></div>' % (_esc(k), _esc(v)) for k, v in LEGEND)
    states = "".join(
        '<div class="lg"><b>%s</b><span>%s</span></div>' % (_esc(k), _esc(v)) for k, v in STATES)
    return (
        '<div id="about" class="about">'
        '<div class="abox">'
        '<div class="ah">WHAT THIS IS</div>'
        '<p class="adef">%s</p>'
        '<div class="aleg">%s</div>'
        '<div class="ah2">THE THREE STATES A CALL CAN BE IN</div>'
        '<div class="aleg st">%s</div>'
        '<button id="abtn" type="button">SHOW ME THE CONSOLE</button>'
        '</div></div>' % (_esc(DEFINITION), legend, states))
