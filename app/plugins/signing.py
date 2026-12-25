"""Who vouches for a plugin.

A signature is made over a package's header, which holds the hash of every file, so it
covers the whole package and one version of it. It says one of two things: that Kroma
**made** the plugin, or that Kroma **endorsed** somebody else's.

This checks signatures and cannot make one: that takes the private key, which is in
neither repository, and ``scripts/sign-kpp`` in the plugins repository. Ed25519 as
RFC 8032 describes it, in plain Python, because Kroma has no other use for a
cryptography package. Checking one takes a few milliseconds.
"""
from __future__ import annotations

import base64
import hashlib
from typing import Any, Mapping, Optional, Sequence, Tuple

#: The public keys Kroma trusts, in hex. A lost or leaked private key is dealt with by
#: replacing its public half here and releasing Kroma.
KROMA_KEYS: Tuple[str, ...] = (
    "4d9415297c5bfcda46354954725e51cc78b93c16577f29ee09e08ebc1bc65e30",
)

MADE = "made"
ENDORSED = "endorsed"

_P = 2**255 - 19
_ORDER = 2**252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, -1, _P) % _P
_ROOT = pow(2, (_P - 1) // 4, _P)               # of -1

# A point as (X, Y, Z, T), with x = X/Z, y = Y/Z and x*y = T/Z.
_Point = Tuple[int, int, int, int]


class Tampered(Exception):
    """A key that Kroma trusts signed this once, and it is not what it was."""


def _point(data: bytes) -> Optional[_Point]:
    """The point that 32 bytes stand for: y, and in the highest bit which x."""
    y = int.from_bytes(data, "little")
    sign, y = y >> 255, y & (1 << 255) - 1
    if y >= _P:
        return None
    square = (y * y - 1) * pow(_D * y * y + 1, -1, _P) % _P
    x = pow(square, (_P + 3) // 8, _P)
    if (x * x - square) % _P:
        x = x * _ROOT % _P
    if (x * x - square) % _P or (x == 0 and sign):
        return None
    if x & 1 != sign:
        x = _P - x
    return x, y, 1, x * y % _P


def _add(one: _Point, two: _Point) -> _Point:
    a = (one[1] - one[0]) * (two[1] - two[0]) % _P
    b = (one[1] + one[0]) * (two[1] + two[0]) % _P
    c = 2 * one[3] * two[3] * _D % _P
    d = 2 * one[2] * two[2] % _P
    e, f, g, h = b - a, d - c, d + c, b + a
    return e * f % _P, g * h % _P, f * g % _P, e * h % _P


def _times(number: int, point: _Point) -> _Point:
    result = (0, 1, 1, 0)
    while number:
        if number & 1:
            result = _add(result, point)
        point = _add(point, point)
        number >>= 1
    return result


_BASE = _point((4 * pow(5, -1, _P) % _P).to_bytes(32, "little"))


def verify(public_key: bytes, message: bytes, signature: bytes) -> bool:
    """Whether *signature* was made over *message* with the private half of *public_key*."""
    if len(public_key) != 32 or len(signature) != 64:
        return False
    key, start = _point(public_key), _point(signature[:32])
    number = int.from_bytes(signature[32:], "little")
    if key is None or start is None or number >= _ORDER:
        return False
    digest = hashlib.sha512(signature[:32] + public_key + message).digest()
    left = _times(number, _BASE)
    right = _add(start, _times(int.from_bytes(digest, "little") % _ORDER, key))
    return ((left[0] * right[2] - right[0] * left[2]) % _P == 0
            and (left[1] * right[2] - right[1] * left[2]) % _P == 0)


def _fits(key: bytes, header: bytes, signature: Mapping[str, Any]) -> bool:
    try:
        role = signature["role"].encode("utf-8")
        return verify(key, b"kroma-kpp " + role + b"\n" + header,
                      base64.b64decode(signature["signature"], validate=True))
    except (KeyError, AttributeError, TypeError, ValueError):
        return False


def trust(header: bytes, signatures: Sequence[Mapping[str, Any]], keys: Sequence[str]) -> str:
    """Who vouches for the package with this *header*: "made", "endorsed" or "".

    A signature by a key Kroma does not know says nothing, since anybody can make one.
    One by a key it does know has to fit, or this raises :class:`Tampered`.
    """
    known = {key[:16]: bytes.fromhex(key) for key in keys}
    roles = set()
    for signature in signatures:
        key = known.get(signature.get("key")) if isinstance(signature.get("key"), str) else None
        if key is None:
            continue
        if not _fits(key, header, signature):
            raise Tampered("This plugin was changed after it was signed.")
        roles.add(signature["role"])
    return next((role for role in (MADE, ENDORSED) if role in roles), "")
