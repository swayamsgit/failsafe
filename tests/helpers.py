import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from failsafe import manifest as manifest_mod  # noqa: E402
from failsafe.harness import base_manifest, deep_merge, ensure_keys, read_seed  # noqa: E402


def build_manifest(tmpdir, patch=None, sign=True, expire=False):
    keys = ensure_keys()
    doc = deep_merge(base_manifest(), patch)
    if expire:
        doc["issuer"]["expires_at"] = "2020-01-01T00:00:00Z"
    path = os.path.join(tmpdir, "manifest.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")
    if sign:
        manifest_mod.sign_manifest(path, read_seed(keys["operator"]["key"]), keys["operator"]["key_id"])
    loaded = manifest_mod.load(path)
    loaded.verify(keys["operator"]["pub"])
    return loaded, keys
