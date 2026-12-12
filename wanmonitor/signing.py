"""Pruefung von Ed25519-Signaturen (RFC 8032) in reinem Python, ohne Fremdpakete.

Damit prueft der Updater, dass ``SHA256SUMS.txt`` wirklich vom Projekt signiert wurde. Wer nur das Release
auf GitHub aendern kann, aber den privaten Schluessel nicht hat, kann so keine fremde EXE unterschieben.
Nur Pruefen, nie Signieren: der private Schluessel liegt ausschliesslich als Secret in GitHub Actions.
"""
from __future__ import annotations

import base64
import hashlib

# Oeffentliche Schluessel, denen der Updater vertraut (Raw 32 Byte, base64). Ein Schluesselwechsel kommt mit
# einem Release, das noch mit dem alten Schluessel signiert ist und den neuen hier ergaenzt.
TRUSTED_KEYS: tuple[str, ...] = (
    'DtL/N2jKXRpGK2EdBVCDqFNwCBPaWM/eTz1T+9JKj9A=',   # Radler Labs, Update-Schluessel seit 2.0.4
)

_P = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, _P - 2, _P) % _P
_SQRT_M1 = pow(2, (_P - 1) // 4, _P)


def _recover_x(y: int, sign: int) -> int | None:
    if y >= _P:
        return None
    x2 = (y * y - 1) * pow(_D * y * y + 1, _P - 2, _P) % _P
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P:
        x = x * _SQRT_M1 % _P
    if (x * x - x2) % _P:
        return None
    if (x & 1) != sign:
        x = _P - x
    return x


def _add(a: tuple, b: tuple) -> tuple:
    p1 = (a[1] - a[0]) * (b[1] - b[0]) % _P
    p2 = (a[1] + a[0]) * (b[1] + b[0]) % _P
    c = 2 * a[3] * b[3] * _D % _P
    d = 2 * a[2] * b[2] % _P
    e, f, g, h = p2 - p1, d - c, d + c, p2 + p1
    return (e * f % _P, g * h % _P, f * g % _P, e * h % _P)


def _mul(s: int, point: tuple) -> tuple:
    result = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            result = _add(result, point)
        point = _add(point, point)
        s >>= 1
    return result


def _equal(a: tuple, b: tuple) -> bool:
    return (a[0] * b[2] - b[0] * a[2]) % _P == 0 and (a[1] * b[2] - b[1] * a[2]) % _P == 0


def _decompress(data: bytes) -> tuple | None:
    if len(data) != 32:
        return None
    y = int.from_bytes(data, 'little')
    sign, y = y >> 255, y & ((1 << 255) - 1)
    x = _recover_x(y, sign)
    if x is None:
        return None
    return (x, y, 1, x * y % _P)


_GY = 4 * pow(5, _P - 2, _P) % _P
_GX = _recover_x(_GY, 0)
_G = (_GX, _GY, 1, _GX * _GY % _P)


def verify(public_key: bytes, message: bytes, signature: bytes) -> bool:
    """True, wenn ``signature`` eine gueltige Ed25519-Signatur von ``message`` unter ``public_key`` ist."""
    if len(public_key) != 32 or len(signature) != 64:
        return False
    a = _decompress(public_key)
    r = _decompress(signature[:32])
    if a is None or r is None:
        return False
    s = int.from_bytes(signature[32:], 'little')
    if s >= _L:
        return False
    h = int.from_bytes(hashlib.sha512(signature[:32] + public_key + message).digest(), 'little') % _L
    return _equal(_mul(s, _G), _add(r, _mul(h, a)))


def verify_trusted(message: bytes, signature_b64: str, keys: tuple[str, ...] | None = None) -> bool:
    """Prueft eine base64-Signatur gegen alle vertrauenswuerdigen Schluessel."""
    try:
        signature = base64.b64decode(signature_b64.strip(), validate=True)
    except (ValueError, TypeError):
        return False
    for key in TRUSTED_KEYS if keys is None else keys:
        try:
            if verify(base64.b64decode(key, validate=True), message, signature):
                return True
        except (ValueError, TypeError):
            continue
    return False
