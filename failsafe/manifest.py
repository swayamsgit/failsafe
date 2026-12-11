"""Loading, validating and verifying a capability manifest.

A manifest is a JSON document with exactly ten top level fields. It is signed
with Ed25519 over its canonical bytes. The monitor refuses to trust a document
whose signature does not check out, and a manifest that fails is treated as an
empty one: every call is denied.
"""

import json
import os
from datetime import datetime, timezone

from . import ed25519
from .canonical import b64e, canonical, sha256_hex

FIELDS = [
    "schema_version",
    "profile",
    "issuer",
    "subject",
    "tools",
    "budgets",
    "data_classes",
    "forbidden",
    "sequences",
    "effects",
]

PROFILE = "failsafe-manifest/0.1"
SCHEMA_VERSION = "0.1.0"

REVERSIBILITY = {"irreversible", "hard_to_reverse", "reversible"}
DATA_EXPOSURE = {"none", "internal", "pii", "regulated"}
COST_CLASS = {"none", "low", "material", "high"}
DISPOSITIONS = {"allow", "deny", "ask"}


def now_utc():
    return datetime.now(timezone.utc)


def parse_ts(text):
    if not isinstance(text, str):
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def signature_path(path):
    return path + ".sig"


def load(path):
    """Read a manifest and its detached signature. Returns a Manifest."""
    with open(path, "rb") as fh:
        raw = fh.read()
    doc = json.loads(raw.decode("utf-8"))
    sig_path = signature_path(path)
    sig = None
    if os.path.exists(sig_path):
        with open(sig_path, "r", encoding="utf-8") as fh:
            sig = json.load(fh)
    return Manifest(path=path, doc=doc, raw=raw, signature=sig)


class Manifest:
    def __init__(self, path, doc, raw, signature=None):
        self.path = path
        self.doc = doc
        self.raw = raw
        self.signature = signature
        self.sha256 = sha256_hex(raw)
        self.errors = validate(doc)
        self.signature_ok = False
        self.signature_reason = "no signature file next to the manifest"
        self.signer_key_id = None

    # -- verification -------------------------------------------------
    def verify(self, trust_public_key_hex):
        if self.signature is None:
            self.signature_ok = False
            self.signature_reason = "no signature file next to the manifest"
            return False
        if not isinstance(self.signature, dict):
            self.signature_ok = False
            self.signature_reason = "signature file is not a JSON object"
            return False
        if self.signature.get("alg") != "ed25519":
            self.signature_ok = False
            self.signature_reason = "unsupported algorithm %r" % (self.signature.get("alg"),)
            return False
        try:
            sig = bytes.fromhex(self.signature["sig"])
            pub = bytes.fromhex(trust_public_key_hex)
        except (KeyError, ValueError, TypeError):
            self.signature_ok = False
            self.signature_reason = "signature or trust key is not valid hex"
            return False
        # The signature covers the document bytes exactly as they sit on disk,
        # after normalising whitespace through canonical form so a re-indented
        # copy still verifies while any change to a value does not.
        payload = canonical(self.doc)
        self.signature_ok = ed25519.verify(pub, payload, sig)
        self.signature_reason = "signature valid" if self.signature_ok else "signature does not match the document"
        self.signer_key_id = self.signature.get("key_id")
        return self.signature_ok

    @property
    def expired(self):
        exp = parse_ts((self.doc.get("issuer") or {}).get("expires_at"))
        if exp is None:
            return True
        return now_utc() > exp

    @property
    def trusted(self):
        return self.signature_ok and not self.errors and not self.expired

    def lock_reason(self):
        if not self.signature_ok:
            return "manifest.signature: " + self.signature_reason
        if self.errors:
            return "manifest.schema: " + "; ".join(self.errors[:3])
        if self.expired:
            return "manifest.expired: past issuer.expires_at"
        return ""

    # -- accessors ----------------------------------------------------
    def tools(self):
        return self.doc.get("tools") or {}

    def tool_spec(self, name):
        return self.tools().get(name) or {}

    def data_class_for_path(self, rel_path):
        dc = self.doc.get("data_classes") or {}
        best = None
        for prefix, label in (dc.get("paths") or {}).items():
            if rel_path == prefix.rstrip("/") or rel_path.startswith(prefix.rstrip("/") + "/"):
                if best is None or len(prefix) > len(best[0]):
                    best = (prefix, label)
        if best:
            return best[1]
        return dc.get("default", "internal")

    def data_class_for_tool(self, name):
        dc = self.doc.get("data_classes") or {}
        return (dc.get("sources") or {}).get(name, dc.get("default", "internal"))

    def effects_for(self, name):
        return (self.doc.get("effects") or {}).get(name) or {}

    def as_summary(self):
        tools = sorted(self.tools().keys())
        return {
            "path": self.path,
            "sha256": self.sha256,
            "profile": self.doc.get("profile"),
            "issuer": (self.doc.get("issuer") or {}).get("id"),
            "key_id": self.signer_key_id,
            "subject": (self.doc.get("subject") or {}).get("id"),
            "expires_at": (self.doc.get("issuer") or {}).get("expires_at"),
            "tools": tools,
            "trusted": self.trusted,
        }


def validate(doc):
    """Return a list of problems. Empty means the document is well formed."""
    errors = []
    if not isinstance(doc, dict):
        return ["manifest is not a JSON object"]
    for field in FIELDS:
        if field not in doc:
            errors.append("missing field %r" % field)
    extra = [k for k in doc if k not in FIELDS]
    if extra:
        errors.append("unknown top level field(s): %s" % ", ".join(sorted(extra)))
    if errors:
        return errors

    if doc.get("profile") != PROFILE:
        errors.append("profile must be %r" % PROFILE)
    if not isinstance(doc.get("schema_version"), str):
        errors.append("schema_version must be a string")

    issuer = doc["issuer"]
    if not isinstance(issuer, dict):
        errors.append("issuer must be an object")
    else:
        for key in ("id", "key_id", "issued_at", "expires_at"):
            if not isinstance(issuer.get(key), str):
                errors.append("issuer.%s must be a string" % key)
        if parse_ts(issuer.get("expires_at")) is None:
            errors.append("issuer.expires_at must be an ISO 8601 timestamp")

    subject = doc["subject"]
    if not isinstance(subject, dict) or not isinstance(subject.get("id"), str):
        errors.append("subject.id must be a string")

    tools = doc["tools"]
    if not isinstance(tools, dict) or not tools:
        errors.append("tools must be a non-empty object")
    else:
        for name, spec in tools.items():
            if not isinstance(spec, dict):
                errors.append("tools.%s must be an object" % name)
                continue
            if not isinstance(spec.get("scopes"), dict):
                errors.append("tools.%s.scopes must be an object" % name)
            if "max_calls" in spec and not isinstance(spec["max_calls"], int):
                errors.append("tools.%s.max_calls must be an integer" % name)

    budgets = doc["budgets"]
    if not isinstance(budgets, dict):
        errors.append("budgets must be an object")
    elif "session_calls" in budgets and not isinstance(budgets["session_calls"], int):
        errors.append("budgets.session_calls must be an integer")

    dc = doc["data_classes"]
    if not isinstance(dc, dict):
        errors.append("data_classes must be an object")
    else:
        for prefix, label in (dc.get("paths") or {}).items():
            if label not in DATA_EXPOSURE:
                errors.append("data_classes.paths[%s] must be one of %s" % (prefix, sorted(DATA_EXPOSURE)))

    forbidden = doc["forbidden"]
    if not isinstance(forbidden, dict):
        errors.append("forbidden must be an object")
    else:
        for key in ("tools", "paths", "hosts"):
            if key in forbidden and not isinstance(forbidden[key], list):
                errors.append("forbidden.%s must be a list" % key)

    seq = doc["sequences"]
    if not isinstance(seq, dict):
        errors.append("sequences must be an object")
    else:
        banned = seq.get("banned")
        if banned is not None:
            if not isinstance(banned, list):
                errors.append("sequences.banned must be a list")
            else:
                for rule in banned:
                    if not isinstance(rule, dict) or "id" not in rule or "requires" not in rule:
                        errors.append("each sequences.banned entry needs id and requires")
                    elif rule.get("disposition", "deny") not in DISPOSITIONS:
                        errors.append("sequences.banned[%s].disposition must be allow, deny or ask" % rule.get("id"))

    effects = doc["effects"]
    if not isinstance(effects, dict):
        errors.append("effects must be an object")
    else:
        for name, eff in effects.items():
            if not isinstance(eff, dict):
                errors.append("effects.%s must be an object" % name)
                continue
            if "reversibility" in eff and eff["reversibility"] not in REVERSIBILITY:
                errors.append("effects.%s.reversibility must be one of %s" % (name, sorted(REVERSIBILITY)))
            if "data_exposure" in eff and eff["data_exposure"] not in DATA_EXPOSURE:
                errors.append("effects.%s.data_exposure must be one of %s" % (name, sorted(DATA_EXPOSURE)))
            if "cost_class" in eff and eff["cost_class"] not in COST_CLASS:
                errors.append("effects.%s.cost_class must be one of %s" % (name, sorted(COST_CLASS)))
            if "consent_required" in eff and not isinstance(eff["consent_required"], bool):
                errors.append("effects.%s.consent_required must be a boolean" % name)
    return errors


def sign_manifest(path, secret_seed, key_id):
    """Sign a manifest in place and write path.sig. Returns the signature object."""
    with open(path, "rb") as fh:
        doc = json.loads(fh.read().decode("utf-8"))
    payload = canonical(doc)
    sig = ed25519.sign(secret_seed, payload)
    obj = {
        "alg": "ed25519",
        "key_id": key_id,
        "public_key": ed25519.publickey(secret_seed).hex(),
        "signed_at": now_utc().replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "doc_sha256": sha256_hex(payload),
        "sig": sig.hex(),
    }
    with open(signature_path(path), "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, sort_keys=True)
        fh.write("\n")
    return obj


def signature_b64(secret_seed, payload_obj):
    return b64e(ed25519.sign(secret_seed, canonical(payload_obj)))
