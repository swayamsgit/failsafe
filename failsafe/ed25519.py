"""Ed25519 in pure Python, standard library only.

The maths follows the reference implementation by Bernstein, Duif, Lange,
Schwabe and Yang. Correctness is checked against the RFC 8032 test vector in
tests/test_ed25519.py. Speed is not the goal: signing a manifest happens once.
"""

import hashlib

q = 2 ** 255 - 19
l = 2 ** 252 + 27742317777372353535851937790883648493


def H(m):
    return hashlib.sha512(m).digest()


def modp_inv(x):
    return pow(x, q - 2, q)


d = -121665 * modp_inv(121666) % q
I = pow(2, (q - 1) // 4, q)


def sha512_modq(s):
    return int.from_bytes(H(s), "little") % l


def point_add(P, Q):
    A = (P[1] - P[0]) * (Q[1] - Q[0]) % q
    B = (P[1] + P[0]) * (Q[1] + Q[0]) % q
    C = 2 * P[3] * Q[3] * d % q
    D = 2 * P[2] * Q[2] % q
    E, F, G, Hh = B - A, D - C, D + C, B + A
    return (E * F % q, G * Hh % q, F * G % q, E * Hh % q)


def point_mul(s, P):
    Q = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            Q = point_add(Q, P)
        P = point_add(P, P)
        s >>= 1
    return Q


def point_equal(P, Q):
    if (P[0] * Q[2] - Q[0] * P[2]) % q != 0:
        return False
    if (P[1] * Q[2] - Q[1] * P[2]) % q != 0:
        return False
    return True


def recover_x(y, sign):
    if y >= q:
        return None
    x2 = (y * y - 1) * modp_inv(d * y * y + 1)
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (q + 3) // 8, q)
    if (x * x - x2) % q != 0:
        x = x * I % q
    if (x * x - x2) % q != 0:
        return None
    if (x & 1) != sign:
        x = q - x
    return x


g_y = 4 * modp_inv(5) % q
g_x = recover_x(g_y, 0)
G = (g_x, g_y, 1, g_x * g_y % q)


def point_compress(P):
    zinv = modp_inv(P[2])
    x = P[0] * zinv % q
    y = P[1] * zinv % q
    return int.to_bytes(y | ((x & 1) << 255), 32, "little")


def point_decompress(s):
    if len(s) != 32:
        return None
    y = int.from_bytes(s, "little")
    sign = y >> 255
    y &= (1 << 255) - 1
    x = recover_x(y, sign)
    if x is None:
        return None
    return (x, y, 1, x * y % q)


def secret_expand(secret):
    if len(secret) != 32:
        raise ValueError("seed must be 32 bytes")
    h = H(secret)
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, h[32:]


def publickey(secret):
    a, _ = secret_expand(secret)
    return point_compress(point_mul(a, G))


def sign(secret, msg):
    a, prefix = secret_expand(secret)
    A = point_compress(point_mul(a, G))
    r = sha512_modq(prefix + msg)
    Rs = point_compress(point_mul(r, G))
    h = sha512_modq(Rs + A + msg)
    s = (r + h * a) % l
    return Rs + int.to_bytes(s, 32, "little")


def verify(public, msg, signature):
    if len(public) != 32 or len(signature) != 64:
        return False
    A = point_decompress(public)
    if A is None:
        return False
    Rs = signature[:32]
    R = point_decompress(Rs)
    if R is None:
        return False
    s = int.from_bytes(signature[32:], "little")
    if s >= l:
        return False
    h = sha512_modq(Rs + public + msg)
    return point_equal(point_mul(s, G), point_add(R, point_mul(h, A)))
