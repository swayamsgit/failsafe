"""A hash chained, signed record of every decision.

Each entry carries the hash of the one before it, so removing or editing an
entry breaks every hash after it. Each entry is signed, so a reader who holds
the public key does not have to trust the machine that wrote it.
"""

import json
import os
import time

from . import ed25519
from .canonical import canonical, sha256_hex

GENESIS = "0" * 64


def _ts():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Ledger:
    def __init__(self, path, seed, key_id):
        self.path = path
        self.seed = seed
        self.key_id = key_id
        self.seq = 0
        self.prev = GENESIS
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        if os.path.exists(path):
            self._resume()
        else:
            open(path, "w", encoding="utf-8").close()

    def _resume(self):
        with open(self.path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                entry = json.loads(line)
                self.seq = entry["seq"]
                self.prev = entry["hash"]

    def append(self, kind, payload):
        self.seq += 1
        body = {"seq": self.seq, "ts": _ts(), "kind": kind, "payload": payload, "prev": self.prev}
        digest = sha256_hex(canonical(body))
        entry = dict(body)
        entry["hash"] = digest
        entry["sig"] = ed25519.sign(self.seed, bytes.fromhex(digest)).hex()
        entry["key_id"] = self.key_id
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")
        self.prev = digest
        return entry

    def entries(self):
        with open(self.path, "r", encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]


def verify(path, public_key_hex):
    """Recompute the chain. Returns a report a third party can read."""
    report = {"path": path, "entries": 0, "ok": True, "first_bad": None, "message": "chain intact, every signature checks out"}
    prev = GENESIS
    pub = bytes.fromhex(public_key_hex)
    with open(path, "r", encoding="utf-8") as fh:
        for index, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                report.update(ok=False, first_bad=index, message="line %d is not JSON" % index)
                return report
            body = {k: entry[k] for k in ("seq", "ts", "kind", "payload", "prev")}
            digest = sha256_hex(canonical(body))
            if entry.get("prev") != prev:
                report.update(ok=False, first_bad=index, message="line %d does not chain to the line before it" % index)
                return report
            if entry.get("hash") != digest:
                report.update(ok=False, first_bad=index, message="line %d was edited after it was written" % index)
                return report
            try:
                sig = bytes.fromhex(entry["sig"])
            except (KeyError, ValueError):
                report.update(ok=False, first_bad=index, message="line %d has no usable signature" % index)
                return report
            if not ed25519.verify(pub, bytes.fromhex(digest), sig):
                report.update(ok=False, first_bad=index, message="line %d is not signed by the holder of the key" % index)
                return report
            prev = digest
            report["entries"] = index
    return report
