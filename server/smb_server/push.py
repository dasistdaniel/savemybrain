"""Benachrichtigungen aufs Handy: ntfy, Gotify, Pushover, Telegram, E-Mail und alles andere, was Apprise kennt.

Ein Ziel ist eine Apprise-Adresse, z. B. ntfys://ntfy.sh/mein-thema. Darin können Zugangsdaten stecken,
deshalb verlässt sie den Server nur mit geschwärzten Geheimnissen. In den Nachrichten stehen keine Inhalte.
"""

from __future__ import annotations

import logging
import re
import threading
from urllib.parse import quote, urlsplit

import apprise
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .db import DB

log = logging.getLogger("smb_server")
# Die Bibliothek schreibt sonst Adressen samt Zugangsdaten ins Log
logging.getLogger("apprise").setLevel(logging.CRITICAL)

MAX_ZIELE = 20


class NeuesZiel(BaseModel):
    """Entweder die Angaben für ntfy oder eine fertige Apprise-Adresse."""

    server: str = Field(default="https://ntfy.sh", max_length=200)
    thema: str = Field(default="", max_length=64)
    token: str = Field(default="", max_length=200)
    adresse: str = Field(default="", max_length=1000)
    # False: nur, wenn jemand den Nachlass-Code eingibt
    alles: bool = True


def ntfy_adresse(server: str, thema: str, token: str) -> str:
    u = urlsplit(server.strip() if "://" in server else "https://" + server.strip())
    if u.scheme not in ("http", "https") or not u.hostname or u.path.strip("/") or u.username:
        raise HTTPException(422, "Die Adresse des ntfy-Servers stimmt nicht, zum Beispiel https://ntfy.sh")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", thema.strip()):
        raise HTTPException(422, "Das Thema darf nur Buchstaben, Ziffern, - und _ enthalten.")
    zugang = f"{quote(token.strip(), safe='')}@" if token.strip() else ""
    return f"{'ntfys' if u.scheme == 'https' else 'ntfy'}://{zugang}{u.netloc}/{thema.strip()}" + ("?auth=token" if zugang else "")


def _verstehe(adresse: str):
    try:
        return apprise.Apprise.instantiate(adresse, suppress_exceptions=True)
    except Exception:
        return None


def _schicken(adresse: str, titel: str, text: str, wichtig: bool) -> bool:
    if wichtig and adresse.startswith(("ntfy://", "ntfys://")):
        adresse += ("&" if "?" in adresse else "?") + "priority=high"
    a = apprise.Apprise()
    if not a.add(adresse):
        return False
    art = apprise.NotifyType.WARNING if wichtig else apprise.NotifyType.INFO
    return bool(a.notify(title=titel, body=text, notify_type=art))


def senden(db: DB, user: str, titel: str, text: str, wichtig: bool = False) -> bool:
    """Wartet auf die Dienste. True, wenn die Nachricht mindestens einen erreicht hat."""
    angekommen = False
    for z in db.all("SELECT * FROM push_ziele WHERE user=?" + ("" if wichtig else " AND alles=1"), user):
        try:
            ok = _schicken(z["adresse"], titel, text, wichtig)
        except Exception:
            ok = False
        if not ok:
            log.warning("Benachrichtigung an Ziel %s kam nicht an", z["id"])
        db.run("UPDATE push_ziele SET fehler=? WHERE id=?", int(not ok), z["id"])
        angekommen = angekommen or ok
    return angekommen


def im_hintergrund(f, *args) -> None:
    threading.Thread(target=f, args=args, daemon=True).start()


def router(db: DB, aktueller_user) -> APIRouter:
    r = APIRouter()

    def zeile(z) -> dict:
        o = _verstehe(z["adresse"])
        ntfy = z["adresse"].startswith(("ntfy://", "ntfys://"))
        return {
            "id": z["id"],
            "dienst": str(o.service_name) if o else "Unbekannt",
            # Das ntfy-Thema braucht man zum Abonnieren, alles andere bleibt geschwärzt
            "adresse": re.sub(r"^ntfy(s?)://(?:[^@/]*@)?([^?]+).*$", r"\2", z["adresse"]) if ntfy else (o.url(privacy=True).split("?")[0] if o else ""),
            "alles": bool(z["alles"]),
            "fehler": bool(z["fehler"]),
        }

    def eigenes(pid: int, user: str):
        z = db.one("SELECT * FROM push_ziele WHERE id=? AND user=?", pid, user)
        if z is None:
            raise HTTPException(404, "Benachrichtigung nicht gefunden")
        return z

    @r.get("/api/push")
    def liste(user: str = Depends(aktueller_user)):
        return [zeile(z) for z in db.all("SELECT * FROM push_ziele WHERE user=? ORDER BY id", user)]

    @r.post("/api/push", status_code=201)
    def anlegen(daten: NeuesZiel, user: str = Depends(aktueller_user)):
        adresse = daten.adresse.strip() or ntfy_adresse(daten.server, daten.thema, daten.token)
        if _verstehe(adresse) is None:
            raise HTTPException(422, "Diese Adresse verstehe ich nicht. Wie sie aussehen muss, steht in der Apprise-Anleitung.")
        if db.one("SELECT count(*) n FROM push_ziele WHERE user=?", user)["n"] >= MAX_ZIELE:
            raise HTTPException(422, f"Mehr als {MAX_ZIELE} gehen nicht.")
        with db.conn() as c:
            pid = c.execute(
                "INSERT INTO push_ziele (user, adresse, alles) VALUES (?,?,?)", (user, adresse, int(daten.alles))
            ).lastrowid
        return zeile(eigenes(pid, user))

    @r.post("/api/push/{pid}/testen")
    def testen(pid: int, user: str = Depends(aktueller_user)):
        z = eigenes(pid, user)
        try:
            ok = _schicken(z["adresse"], "SaveMyBrain", "Das ist ein Test. Benachrichtigungen kommen an.", False)
        except Exception:
            ok = False
        db.run("UPDATE push_ziele SET fehler=? WHERE id=?", int(not ok), pid)
        return zeile(eigenes(pid, user))

    @r.delete("/api/push/{pid}")
    def entfernen(pid: int, user: str = Depends(aktueller_user)):
        eigenes(pid, user)
        db.run("DELETE FROM push_ziele WHERE id=?", pid)
        return {"ok": True}

    return r
