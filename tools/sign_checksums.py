"""Signiert dist/SHA256SUMS.txt mit dem Ed25519-Schluessel aus dem Secret UPDATE_SIGNING_KEY (nur in GitHub Actions).

Schreibt SHA256SUMS.txt.sig (base64). Bricht ab, wenn der Schluessel fehlt oder sein oeffentlicher Teil nicht in
wanmonitor/signing.py steht, denn dann wuerde die App das Update ablehnen.
"""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from wanmonitor import signing  # noqa: E402


def main(path: str) -> int:
    seed_b64 = os.environ.get('UPDATE_SIGNING_KEY', '').strip()
    if not seed_b64:
        print('UPDATE_SIGNING_KEY fehlt.', file=sys.stderr)
        return 1
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(seed_b64, validate=True))
    public = base64.b64encode(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode('ascii')
    if public not in signing.TRUSTED_KEYS:
        print('Der Signaturschluessel passt zu keinem Schluessel in wanmonitor/signing.py.', file=sys.stderr)
        return 1
    sums = Path(path).read_bytes()
    signature = base64.b64encode(key.sign(sums)).decode('ascii')
    if not signing.verify_trusted(sums, signature):
        print('Eigene Pruefung der Signatur fehlgeschlagen.', file=sys.stderr)
        return 1
    Path(path + '.sig').write_text(signature + '\n', encoding='ascii')
    print(f'{path}.sig geschrieben (Schluessel {public[:8]}…).')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'dist/SHA256SUMS.txt'))
