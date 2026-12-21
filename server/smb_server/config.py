"""Einstellungen kommen aus Umgebungsvariablen (siehe .env.example)."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path


WORKER_TOKEN_DATEI = "worker-token"


def worker_token_aus_datei(daten: Path) -> str:
    """Token für den Abschreib-Dienst: beim ersten Start erzeugt und in daten/ abgelegt.

    Der Worker im selben Compose-Projekt liest es dort mit, man muss also nichts eintragen.
    Ein Worker auf einem anderen Rechner bekommt den Inhalt dieser Datei als SMB_WORKER_TOKEN.
    """
    datei = daten / WORKER_TOKEN_DATEI
    if datei.exists() and (token := datei.read_text().strip()):
        return token
    daten.mkdir(parents=True, exist_ok=True)
    token = secrets.token_hex(32)
    # Nur für den eigenen Nutzer lesbar (App und Worker laufen mit derselben Nutzer-ID)
    fd = os.open(datei, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(token + "\n")
    return token


@dataclass
class Settings:
    archiv: Path
    daten: Path
    fragen: Path
    web: Path | None
    user: str
    anzeigename: str
    passwort_hash: str
    worker_token: str
    # None: nach der Anfrage, also gesetzt, sobald die Seite über HTTPS aufgerufen wird
    cookie_secure: bool | None = None
    max_upload: int = 8 * 1024**3
    rescan_sekunden: int = 300
    extra: dict = field(default_factory=dict)

    @classmethod
    def from_env(cls) -> "Settings":
        def pfad(name: str, default: str) -> Path:
            return Path(os.environ.get(name, default))

        web = os.environ.get("SMB_WEB", "/app/web")
        daten = pfad("SMB_DATEN", "/daten")
        return cls(
            archiv=pfad("SMB_ARCHIV", "/archiv"),
            daten=daten,
            fragen=pfad("SMB_FRAGEN", "/app/fragen"),
            web=Path(web) if web else None,
            user=os.environ.get("SMB_USER", ""),
            anzeigename=os.environ.get("SMB_ANZEIGENAME", ""),
            passwort_hash=os.environ.get("SMB_PASSWORT_HASH", ""),
            worker_token=os.environ.get("SMB_WORKER_TOKEN") or worker_token_aus_datei(daten),
            cookie_secure={"1": True, "0": False}.get(os.environ.get("SMB_COOKIE_SECURE", "")),
            rescan_sekunden=int(os.environ.get("SMB_RESCAN_SEKUNDEN", "300")),
        )
