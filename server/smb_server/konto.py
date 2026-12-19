"""Das Konto des Erzählers: Name, Passwort und Profil (für wen erzählt wird).

Liegt in daten/konto.json und wird beim ersten Aufruf im Browser angelegt.
Bestehende Installationen können Name und Passwort-Hash weiter über die .env setzen
(SMB_USER, SMB_ANZEIGENAME, SMB_PASSWORT_HASH); dann gilt die .env und das Passwort
lässt sich nicht in der App ändern. Das Profil (Rolle, Publikum) liegt immer in konto.json.

Damit niemand Fremdes eine frisch gestartete Instanz übernimmt, braucht die Einrichtung
einen Code, der nur im Log der App steht.
"""

from __future__ import annotations

import json
import logging
import os
import secrets
from dataclasses import asdict, dataclass
from pathlib import Path

log = logging.getLogger("smb_server")

KONTO_DATEI = "konto.json"
CODE_DATEI = "einrichtungscode"
ROLLEN = ("", "Vater", "Mutter", "Opa", "Oma")
PUBLIKUM = ("Kinder", "Enkel", "Familie")


@dataclass
class Konto:
    user: str = ""
    anzeigename: str = ""
    passwort_hash: str = ""
    rolle: str = ""
    publikum: str = "Kinder"
    # True: Name und Passwort kommen aus der .env
    aus_env: bool = False

    @property
    def eingerichtet(self) -> bool:
        return bool(self.user and self.passwort_hash)


def _schreiben(datei: Path, inhalt: str) -> None:
    """Nur für den eigenen Nutzer lesbar, und erst fertig geschrieben sichtbar."""
    datei.parent.mkdir(parents=True, exist_ok=True)
    tmp = datei.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(inhalt)
    tmp.replace(datei)


def laden(daten: Path, user: str = "", anzeigename: str = "", passwort_hash: str = "") -> Konto:
    """konto.json lesen; Werte aus der .env (falls gesetzt) haben Vorrang."""
    k = Konto()
    datei = daten / KONTO_DATEI
    if datei.exists():
        roh = json.loads(datei.read_text())
        k = Konto(**{f: roh[f] for f in ("user", "anzeigename", "passwort_hash", "rolle", "publikum") if f in roh})
    if passwort_hash:
        k.user = user or k.user or "ich"
        k.anzeigename = anzeigename or k.anzeigename or k.user.capitalize()
        k.passwort_hash = passwort_hash
        k.aus_env = True
    return k


def speichern(daten: Path, k: Konto) -> None:
    roh = asdict(k)
    roh.pop("aus_env")
    if k.aus_env:
        # Was aus der .env kommt, gehört nicht in die Datei
        for f in ("user", "anzeigename", "passwort_hash"):
            roh.pop(f)
    _schreiben(daten / KONTO_DATEI, json.dumps(roh, ensure_ascii=False, indent=2) + "\n")


def einrichtungscode(daten: Path) -> str:
    """Code für die Ersteinrichtung: einmal erzeugt, bis zur Einrichtung gleich."""
    datei = daten / CODE_DATEI
    if datei.exists() and (code := datei.read_text().strip()):
        return code
    # Ohne leicht verwechselbare Zeichen, zum Abtippen vom Bildschirm
    zeichen = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    code = "".join(secrets.choice(zeichen) for _ in range(8))
    _schreiben(datei, code + "\n")
    return code


def code_entfernen(daten: Path) -> None:
    (daten / CODE_DATEI).unlink(missing_ok=True)
