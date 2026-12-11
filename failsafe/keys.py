"""Key custody.

The small things that decide whether a signing key is a key or a rumour: who
can read the file, whether it is the length it claims to be, and whether two
people are looking at the same one. None of this is exotic. All of it is what
a deployment breaks on.
"""

import hashlib
import os
import stat


class KeyCustodyError(Exception):
    pass


def write_private(path, seed):
    if len(seed) != 32:
        raise KeyCustodyError("an Ed25519 seed is 32 bytes")
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, (seed.hex() + "\n").encode("ascii"))
    finally:
        os.close(fd)
    os.chmod(path, 0o600)


def load_private(path, allow_loose=False):
    try:
        info = os.stat(path)
    except FileNotFoundError:
        raise KeyCustodyError("no private key at %s" % path)
    mode = stat.S_IMODE(info.st_mode)
    if mode & 0o077 and not allow_loose:
        raise KeyCustodyError(
            "private key %s is readable by group or others (mode %o). Run chmod 600, or pass --allow-loose-key if you mean it." % (path, mode)
        )
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read().strip()
    try:
        seed = bytes.fromhex(text)
    except ValueError:
        raise KeyCustodyError("%s is not hex" % path)
    if len(seed) != 32:
        raise KeyCustodyError("%s holds %d bytes, an Ed25519 seed is 32" % (path, len(seed)))
    return seed


def load_public(path):
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read().strip()
    try:
        raw = bytes.fromhex(text)
    except ValueError:
        raise KeyCustodyError("%s is not hex" % path)
    if len(raw) != 32:
        raise KeyCustodyError("%s holds %d bytes, an Ed25519 public key is 32" % (path, len(raw)))
    return text


def fingerprint(public_key_hex):
    digest = hashlib.sha256(bytes.fromhex(public_key_hex)).hexdigest()
    return "sha256:" + digest[:32]
