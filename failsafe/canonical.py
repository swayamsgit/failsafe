"""Canonical JSON and small encoding helpers.

Everything that gets signed or hashed goes through canonical(). It sorts keys,
drops whitespace and encodes UTF-8, so the same document always produces the
same bytes no matter who wrote it.
"""

import base64
import hashlib
import json


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def b64e(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return base64.b64encode(data).decode("ascii")


def b64d(text):
    return base64.b64decode(text.encode("ascii"))


def short_hash(value, length=12):
    if not isinstance(value, (str, bytes)):
        value = canonical(value)
    return sha256_hex(value)[:length]
