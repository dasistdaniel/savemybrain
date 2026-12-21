"""Anmeldung für Phase 1: ein Nutzer, Passwort als scrypt-Hash, Sitzung per Cookie.

Passkeys kommen, sobald die Seite unter ihrer Domain mit HTTPS läuft.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sys
import time
from collections import defaultdict, deque

COOKIE = "smb_sitzung"
SITZUNG_TAGE = 90


def hash_passwort(passwort: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(passwort.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    # Doppelpunkte statt "$", weil Docker Compose "$" in .env-Dateien ersetzt
    return f"scrypt:{salt.hex()}:{h.hex()}"


def pruefe_passwort(passwort: str, gespeichert: str) -> bool:
    try:
        art, salt_hex, h_hex = gespeichert.strip().split(":")
    except ValueError:
        return False
    if art != "scrypt":
        return False
    neu = hash_passwort(passwort, bytes.fromhex(salt_hex)).split(":")[2]
    return hmac.compare_digest(neu, h_hex)


def cookie_sicher(einstellung: bool | None, schema: str) -> bool:
    """Darf der Browser das Cookie nur über HTTPS schicken? Ohne Einstellung entscheidet der Aufruf
    (hinter einem Proxy dessen X-Forwarded-Proto)."""
    return schema == "https" if einstellung is None else einstellung


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Drossel:
    """Höchstens `max_versuche` Fehlversuche pro Adresse in `fenster` Sekunden."""

    def __init__(self, max_versuche: int = 10, fenster: float = 600):
        self.max = max_versuche
        self.fenster = fenster
        self.fehler: dict[str, deque] = defaultdict(deque)

    def gesperrt(self, adresse: str) -> bool:
        q = self.fehler[adresse]
        jetzt = time.monotonic()
        while q and jetzt - q[0] > self.fenster:
            q.popleft()
        return len(q) >= self.max

    def fehlschlag(self, adresse: str) -> None:
        self.fehler[adresse].append(time.monotonic())


if __name__ == "__main__":
    import getpass

    pw = sys.argv[1] if len(sys.argv) > 1 else getpass.getpass("Passwort: ")
    print(hash_passwort(pw))
