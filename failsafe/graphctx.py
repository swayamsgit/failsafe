"""Graphify context: the code graph, asked before a capability is minted.

The rule book reads one call in isolation. It cannot tell you whether the
function that performs the effect is still only reachable through the gateway,
which is the promise the manifest makes. The code graph can, because that is a
question about the shape of the program rather than about the arguments.

`graphify extract . --code-only` writes graphify-out/graph.json. This module
loads it, walks it, and answers three questions on every call:

  surface     which effect functions the dispatch table can actually reach
  containment does every path to this tool's effect still run through the gateway
  drift       does the code dispatch a tool the manifest does not declare

It never calls a model and never opens a socket. A missing graph is a no
opinion, which leaves the policy engine's decision alone. The checks can only
add friction, never remove it, so a broken or absent graph fails safe.
"""

import json
import os

DISPATCH_FILE = "failsafe/tools.py"
GATEWAY_FILE = "failsafe/gateway.py"

# Function label in the graph -> tool name in the manifest.
EFFECT_TOOLS = {
    "fs.read()": "fs.read",
    "fs_read()": "fs.read",
    "fs_write()": "fs.write",
    "fs.write()": "fs.write",
    "http_fetch()": "http.fetch",
    "mail_send()": "mail.send",
    "exec_run()": "exec.run",
    "shell()": "shell",
}

SKIP_RELATIONS = ("imports_from", "imports", "contains")


class Graph:
    """A thin, dependency free view over graphify-out/graph.json."""

    def __init__(self, path):
        self.path = path
        with open(path, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
        self.doc = doc
        self.nodes = {n["id"]: n for n in doc.get("nodes") or [] if "id" in n}
        self.out = {}
        self.inn = {}
        for link in doc.get("links") or doc.get("edges") or []:
            src, dst = link.get("source"), link.get("target")
            if src not in self.nodes or dst not in self.nodes:
                continue
            rel = link.get("relation") or ""
            self.out.setdefault(src, []).append((dst, rel))
            self.inn.setdefault(dst, []).append((src, rel))
        self._cache = {}

    # -- facts ---------------------------------------------------------
    def summary(self):
        return {
            "file": os.path.basename(self.path),
            "nodes": len(self.nodes),
            "edges": sum(len(v) for v in self.out.values()),
            "communities": len({n.get("community") for n in self.nodes.values()
                                if n.get("community") is not None}),
        }

    def by_file(self, name):
        return [nid for nid, n in self.nodes.items()
                if (n.get("source_file") or "").endswith(name)]

    def label_of(self, nid):
        return (self.nodes.get(nid) or {}).get("label") or nid

    def where(self, nid):
        node = self.nodes.get(nid) or {}
        return "%s %s" % (node.get("source_file") or "", node.get("source_location") or "")

    def callers(self, nid):
        return [(src, rel) for src, rel in self.inn.get(nid, ()) if rel not in SKIP_RELATIONS]

    # -- the surface ---------------------------------------------------
    def surface(self):
        """What the dispatch table in tools.py can actually call."""
        if "surface" in self._cache:
            return self._cache["surface"]
        found = []
        for nid in self.by_file(DISPATCH_FILE):
            for dst, rel in self.out.get(nid, ()):
                if rel in ("indirect_call", "calls"):
                    label = self.label_of(dst)
                    if label in EFFECT_TOOLS:
                        found.append({"node": dst, "label": label, "tool": EFFECT_TOOLS[label],
                                      "where": self.where(dst)})
        self._cache["surface"] = found
        return found

    def effect_nodes(self, tool):
        return [item["node"] for item in self.surface() if item["tool"] == tool]

    def drift(self, declared):
        """Effect functions the code can dispatch that the manifest never declares."""
        declared = set(declared or ())
        return [item for item in self.surface() if item["tool"] not in declared]

    # -- the containment check -----------------------------------------
    def containment(self, tool):
        """Every path to this tool's effect must pass through the gateway."""
        effects = self.effect_nodes(tool)
        if not effects:
            return {"checked": False, "why": "the graph has no effect function for %s" % tool}
        report = {"checked": True, "effects": [], "bypasses": [], "chokepoint": None}
        for nid in effects:
            callers = self.callers(nid)
            entry = {"label": self.label_of(nid), "where": self.where(nid),
                     "callers": [{"label": self.label_of(src), "file": self.where(src).split(" ")[0]}
                                 for src, _rel in callers]}
            report["effects"].append(entry)
            for src, _rel in callers:
                file = self.where(src).split(" ")[0]
                if file.endswith(DISPATCH_FILE) or file.startswith("tests/"):
                    continue
                report["bypasses"].append({"label": self.label_of(src), "file": file})
        for nid in self.by_file(DISPATCH_FILE):
            if self.label_of(nid) != "execute()":
                continue
            for src, _rel in self.callers(nid):
                file = self.where(src).split(" ")[0]
                if file.endswith(GATEWAY_FILE):
                    report["chokepoint"] = {"label": self.label_of(src), "file": file}
                elif not file.startswith("tests/"):
                    report["bypasses"].append({"label": self.label_of(src), "file": file})
        report["contained"] = report["checked"] and not report["bypasses"] and bool(report["chokepoint"])
        return report

    # -- the question the monitor asks ---------------------------------
    def assess(self, tool, args, declared):
        """The graph's opinion on one capability request."""
        try:
            report = self.containment(tool)
        except (OSError, ValueError) as exc:
            return {"applies": False, "why": "graph unreadable: %s" % exc}
        drift = self.drift(declared)
        out = {
            "applies": True,
            "tool": tool,
            "contained": report.get("contained", False),
            "bypasses": report.get("bypasses", []),
            "chokepoint": report.get("chokepoint"),
            "drift": [{"tool": d["tool"], "label": d["label"], "where": d["where"]} for d in drift],
            "graph": self.summary(),
        }
        if drift:
            out["verdict"] = "drift"
            out["reason"] = "the code can dispatch %s, which the manifest does not declare" % ", ".join(
                sorted({d["tool"] for d in drift}))
        elif report.get("checked") and not report.get("contained"):
            out["verdict"] = "bypass"
            names = sorted({b["label"] for b in report.get("bypasses", [])})
            out["reason"] = "a path to %s skips the gateway: %s" % (tool, ", ".join(names) or "no chokepoint")
        elif not report.get("checked"):
            out["verdict"] = "unknown"
            out["reason"] = report.get("why", "no effect function in the graph")
        else:
            out["verdict"] = "contained"
            out["reason"] = "the only path to %s is the gateway" % tool
        return out


def load(path=None, root=None):
    """Load the graph if it is there. A missing graph is not an error."""
    candidates = [path, os.environ.get("FAILSAFE_GRAPH")]
    if root:
        candidates.append(os.path.join(root, "graphify-out", "graph.json"))
    candidates.append(os.path.join(os.getcwd(), "graphify-out", "graph.json"))
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return Graph(candidate)
    return None
