"""Nachlass: ein ausgedruckter Brief mit 12 Wörtern öffnet das Archiv nach dem Tod des Erzählers.

Wer die Wörter eingibt, startet eine Wartezeit. Der Erzähler wird benachrichtigt und kann stoppen, auch noch
nach Ablauf. Stoppt niemand, gelten danach die Freigaben „nach meinem Tod“, und wer den Brief hat, meldet sich
mit den Wörtern als Verwalter an: alles lesen, herunterladen, freigeben und Zugänge für die Familie vergeben.
Ändern und löschen kann er nichts.

Es läuft keine Uhr mit, die ausfallen könnte: ob die Wartezeit um ist, ergibt sich bei jeder Anfrage neu.
"""

from __future__ import annotations

import datetime as dt
import difflib
import re
import secrets
import time
import zipfile
from pathlib import Path
from typing import Callable, Iterator

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from smb_shared.archive import ARCHIVIERT, PAPIERKORB

from . import auth, push
from .config import Settings
from .db import DB
from .konto import Konto
from .woerter import WOERTER

COOKIE = "smb_nachlass"
ANZAHL = 12
WARTE_TAGE = 30
ERINNERN_NACH_TAGEN = 5

# Alles, was ein Verwalter darf. Was hier fehlt, ist verboten
VERWALTER_DARF = {
    ("GET", "/api/ich"),
    ("GET", "/api/geschichten"),
    ("GET", "/api/geschichten/{gid}"),
    ("GET", "/api/geschichten/{gid}/dateien/{datei}"),
    ("GET", "/api/geschichten/{gid}/vorschau/{datei}"),
    # nur die Freigabe, siehe app.py
    ("PATCH", "/api/geschichten/{gid}"),
    ("POST", "/api/suche"),
    ("GET", "/api/zugaenge"),
    ("POST", "/api/zugaenge"),
    ("POST", "/api/zugaenge/{zid}/pin"),
    ("DELETE", "/api/zugaenge/{zid}"),
    ("GET", "/api/herunterladen"),
}

_NACH_ANFANG = {w[:4].lower(): w for w in WOERTER}


class Brief(BaseModel):
    passwort: str = Field(max_length=200)


class Code(BaseModel):
    woerter: str = Field(max_length=500)


def code_lesen(text: str) -> list[str]:
    """Die Wörter in fester Schreibweise. Es zählen die ersten vier Buchstaben, so schaden Tippfehler weiter hinten nicht."""
    roh = re.findall(r"[^\W\d_]+", text)
    if len(roh) != ANZAHL:
        raise HTTPException(422, f"Es müssen genau {ANZAHL} Wörter sein, das waren {len(roh)}.")
    raus = []
    for nr, w in enumerate(roh, 1):
        wort = _NACH_ANFANG.get(w[:4].lower())
        if wort is None:
            nah = difflib.get_close_matches(w.capitalize(), WOERTER, n=1, cutoff=0.6)
            raise HTTPException(422, f"Wort {nr} („{w}“) gibt es nicht." + (f" Vielleicht „{nah[0]}“?" if nah else ""))
        raus.append(wort)
    return raus


def stand(db: DB, user: str) -> dict:
    n = db.one("SELECT * FROM nachlass WHERE user=?", user)
    start = n["ausgeloest"] if n else None
    ende = start + n["warte_tage"] * 86400 if start else None
    return {
        "brief": n["erstellt"] if n else None,
        "warte_tage": n["warte_tage"] if n else WARTE_TAGE,
        "ausgeloest": start,
        "frei_ab": ende,
        "frei": bool(ende and ende <= time.time()),
    }


def eingetreten(db: DB, user: str) -> bool:
    return stand(db, user)["frei"]


def verwalter_von(db: DB, request: Request) -> str | None:
    """Der Nutzer, dessen Archiv der angemeldete Verwalter betreut. Gestoppt heißt: sofort abgemeldet."""
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    n = db.one("SELECT user FROM nachlasssitzungen WHERE token_hash=? AND ablauf>?", auth.token_hash(token), time.time())
    return n["user"] if n and eingetreten(db, n["user"]) else None


def verwalter_darf(request: Request) -> bool:
    return (request.method, getattr(request.scope.get("route"), "path", "")) in VERWALTER_DARF


def datum(t: float) -> str:
    return dt.datetime.fromtimestamp(t).strftime("%d.%m.%Y")


def benachrichtigen(db: DB, user: str) -> None:
    """Meldet den Beginn der Wartezeit, erinnert alle paar Tage und meldet das Ende. Was nicht ankam, geht erneut raus."""
    n, st = db.one("SELECT * FROM nachlass WHERE user=?", user), stand(db, user)
    if not st["ausgeloest"]:
        return
    if st["frei"]:
        if not n["ende_gemeldet"] and push.senden(
            db, user, "Dein Archiv ist jetzt geöffnet",
            "Die Wartezeit nach Eingabe deines Nachlass-Codes ist um. Lebst du noch? In SaveMyBrain kannst du das weiterhin stoppen.",
            True,
        ):
            db.run("UPDATE nachlass SET ende_gemeldet=1 WHERE user=? AND ausgeloest=?", user, st["ausgeloest"])
    elif not n["gemeldet"] or time.time() - n["gemeldet"] > ERINNERN_NACH_TAGEN * 86400:
        if push.senden(
            db, user, "Jemand hat deinen Nachlass-Code eingegeben",
            f"Am {datum(st['frei_ab'])} öffnet sich dein Archiv. War das nicht gewollt? Öffne SaveMyBrain und tippe auf Stoppen.",
            True,
        ):
            db.run("UPDATE nachlass SET gemeldet=? WHERE user=? AND ausgeloest=?", time.time(), user, st["ausgeloest"])


def alle_benachrichtigen(db: DB) -> None:
    for n in db.all("SELECT user FROM nachlass WHERE ausgeloest IS NOT NULL"):
        benachrichtigen(db, n["user"])


class _Puffer:
    """Nimmt auf, was zipfile schreibt, und gibt es stückweise weiter: so liegt das Archiv nie ganz im Speicher."""

    def __init__(self):
        self.teile: list[bytes] = []

    def write(self, b) -> int:
        self.teile.append(bytes(b))
        return len(b)

    def flush(self) -> None:
        pass

    def leeren(self) -> bytes:
        raus, self.teile = b"".join(self.teile), []
        return raus


def als_zip(wurzel: Path, user: str) -> Iterator[bytes]:
    """Das Archiv eines Nutzers. Was er gelöscht hat, bleibt draußen."""
    basis = wurzel / user
    draussen = {basis / ARCHIVIERT, basis / PAPIERKORB}
    dateien = [p for p in sorted(wurzel.glob("*.md")) if p.is_file()]
    dateien += [p for p in sorted(basis.rglob("*")) if p.is_file() and not p.is_symlink() and not draussen & set(p.parents)]
    puffer = _Puffer()
    with zipfile.ZipFile(puffer, "w", zipfile.ZIP_STORED) as z:
        for p in dateien:
            try:
                info, quelle = zipfile.ZipInfo.from_file(p, p.relative_to(wurzel).as_posix(), strict_timestamps=False), p.open("rb")
            except OSError:
                continue  # gerade umgezogen oder entfernt
            with quelle, z.open(info, "w", force_zip64=True) as ziel:
                while stueck := quelle.read(1 << 20):
                    ziel.write(stueck)
                    yield puffer.leeren()
    yield puffer.leeren()


def router(
    s: Settings, db: DB, konto: Konto, aktueller_user: Callable, gedrosselt: Callable, fehlversuch: Callable
) -> APIRouter:
    r = APIRouter()

    def passwort_pruefen(passwort: str, request: Request) -> None:
        if gedrosselt(request):
            raise HTTPException(429, "Zu viele Versuche. Bitte später noch einmal.")
        if not auth.pruefe_passwort(passwort, konto.passwort_hash):
            fehlversuch(request)
            raise HTTPException(403, "Das Passwort stimmt nicht.")

    @r.get("/api/nachlass")
    def ansehen(user: str = Depends(aktueller_user)):
        return stand(db, user)

    @r.post("/api/nachlass/brief", status_code=201)
    def neuer_brief(daten: Brief, request: Request, user: str = Depends(aktueller_user)):
        """Neuer Code. Der alte gilt ab sofort nicht mehr. Gespeichert wird nur die Prüfsumme."""
        passwort_pruefen(daten.passwort, request)
        woerter = [secrets.choice(WOERTER) for _ in range(ANZAHL)]
        db.run("DELETE FROM nachlasssitzungen WHERE user=?", user)
        db.run(
            "INSERT OR REPLACE INTO nachlass (user, code_hash, erstellt, warte_tage) VALUES (?,?,?,?)",
            user, auth.token_hash(" ".join(woerter)), time.time(), WARTE_TAGE,
        )
        return {"woerter": woerter, "stand": stand(db, user)}

    @r.post("/api/nachlass/ungueltig")
    def brief_ungueltig(user: str = Depends(aktueller_user)):
        db.run("DELETE FROM nachlasssitzungen WHERE user=?", user)
        db.run("DELETE FROM nachlass WHERE user=?", user)
        return stand(db, user)

    @r.post("/api/nachlass/stoppen")
    def stoppen(user: str = Depends(aktueller_user)):
        """Der Erzähler lebt. Geht auch nach Ablauf der Wartezeit. Der Brief bleibt gültig."""
        db.run("UPDATE nachlass SET ausgeloest=NULL, gemeldet=NULL, ende_gemeldet=0 WHERE user=?", user)
        db.run("DELETE FROM nachlasssitzungen WHERE user=?", user)
        return stand(db, user)

    @r.post("/api/nachlass/code")
    def code_eingeben(daten: Code, request: Request, response: Response):
        """Ohne Anmeldung: startet die Wartezeit, oder öffnet das Archiv, wenn sie um ist."""
        if gedrosselt(request):
            raise HTTPException(429, "Zu viele Versuche. Bitte später noch einmal.")
        n = db.one("SELECT * FROM nachlass WHERE code_hash=?", auth.token_hash(" ".join(code_lesen(daten.woerter))))
        if n is None:
            fehlversuch(request)
            raise HTTPException(403, "Dieser Code gilt nicht. Vielleicht gibt es einen neueren Brief?")
        user = n["user"]
        if db.run("UPDATE nachlass SET ausgeloest=? WHERE user=? AND ausgeloest IS NULL", time.time(), user).rowcount:
            push.im_hintergrund(benachrichtigen, db, user)
        st = stand(db, user)
        if st["frei"]:
            sitzung, dauer = secrets.token_urlsafe(32), auth.SITZUNG_TAGE * 86400
            db.run("DELETE FROM nachlasssitzungen WHERE ablauf<?", time.time())
            db.run("INSERT INTO nachlasssitzungen VALUES (?,?,?)", auth.token_hash(sitzung), user, time.time() + dauer)
            response.set_cookie(
                COOKIE, sitzung, max_age=dauer, path="/api", httponly=True, samesite="lax",
                secure=auth.cookie_sicher(s.cookie_secure, request.url.scheme),
            )
        return {"von": konto.anzeigename, "frei": st["frei"], "frei_ab": st["frei_ab"]}

    @r.get("/api/herunterladen")
    def herunterladen(user: str = Depends(aktueller_user)):
        name = f"erinnerungen-{user}-{dt.date.today().isoformat()}.zip"
        return StreamingResponse(
            als_zip(s.archiv, user), media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"},
        )

    return r
