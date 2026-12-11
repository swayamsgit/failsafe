"""The capability broker.

The monitor decides. The broker turns an allowed decision into a token that is
bound to one tool, one argument set, one session, and a few seconds of life.
The gateway will not act without one, so a monitor that says yes is the only
road to an effect.
"""

import secrets
import time

from . import ed25519
from .canonical import b64d, b64e, canonical, sha256_hex


class Broker:
    def __init__(self, seed, key_id, ttl_seconds=5):
        self.seed = seed
        self.key_id = key_id
        self.public_key = ed25519.publickey(seed).hex()
        self.ttl = ttl_seconds
        self.revoked = False
        self.revoked_at = None
        self.revocation_reason = None

    def revoke(self, reason="revoked by operator"):
        self.revoked = True
        self.revoked_at = time.time()
        self.revocation_reason = reason

    def mint(self, tool, args, subject, session, data_class):
        now = int(time.time())
        claims = {
            "v": 1,
            "jti": "cap-" + secrets.token_hex(8),
            "iss": "broker:" + self.key_id,
            "sub": subject,
            "session": session,
            "tool": tool,
            "args_sha256": sha256_hex(canonical(args)),
            "data_class": data_class,
            "iat": now,
            "exp": now + self.ttl,
            "one_time": True,
        }
        signature = ed25519.sign(self.seed, canonical(claims))
        return b64e(canonical({"claims": claims, "sig": signature.hex()})), claims

    @staticmethod
    def verify(public_key_hex, token_b64, tool, args, seen_jti, now=None, leeway=2.0):
        """Check a token. Returns (ok, reason, claims).

        The clock is allowed to be `leeway` seconds out in the direction that
        would otherwise accept a token early. A token dated further in the
        future is refused: a gateway whose clock runs slow is how a stolen
        token gets a longer life than the broker intended.
        """
        now = time.time() if now is None else now
        try:
            envelope = __import__("json").loads(b64d(token_b64))
            claims = envelope["claims"]
            signature = bytes.fromhex(envelope["sig"])
        except Exception:
            return False, "token is not readable", None
        if not ed25519.verify(bytes.fromhex(public_key_hex), canonical(claims), signature):
            return False, "token signature is not from the broker", None
        if claims.get("iat", 0) > now + leeway:
            return False, "token is dated %ss in the future" % round(claims.get("iat", 0) - now, 1), claims
        if claims.get("exp", 0) < now:
            return False, "token expired after %ss" % (claims.get("exp", 0) - claims.get("iat", 0)), claims
        if claims.get("tool") != tool:
            return False, "token is for %s, not %s" % (claims.get("tool"), tool), claims
        if claims.get("args_sha256") != sha256_hex(canonical(args)):
            return False, "token was minted for different arguments", claims
        if claims.get("jti") in seen_jti:
            return False, "token already used", claims
        return True, "ok", claims
