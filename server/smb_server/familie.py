"""Lesezugang für die Familie: ein Link pro Person, auf Wunsch mit PIN.

Wer sich damit anmeldet, kann freigegebene Geschichten ansehen und Fragen stellen, sonst nichts.
Freigegeben ist eine Geschichte für alle (`freigabe: familie`) oder für einzelne (`freigabe: personen`).
`freigabe: nach-meinem-tod` gilt erst nach der Wartezeit des Nachlass-Codes, siehe nachlass.py. Die Sitzung hat ein eigenes Cookie und gilt nur für die Adressen unter /api/familie/.
"""

from __future__ import annotations

import json
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from smb_shared import StoryFile
from smb_shared.archive import fotos_von, freigegeben_fuer, tags_aufraeumen
from smb_shared.verzeichnis import namen_liste

from . import auth, fotos, nachlass, push, suche
from .config import Settings
from .db import DB
from .konto import Konto

COOKIE = "smb_familie"
# Was ein Zugang sehen darf; erwartet die Geschichte als g und danach die Werte aus frei_werte()
FREI_SQL = (
    "(g.freigabe='familie' OR ((g.freigabe='personen' OR (? AND g.freigabe='nach-meinem-tod')) "
    "AND ((g.freigabe!='personen' AND g.freigegeben_fuer='[]') "
    "OR EXISTS (SELECT 1 FROM json_each(g.freigegeben_fuer) WHERE value=?))))"
)
# Danach ist der Zugang zu, bis der Erzähler eine neue PIN vergibt. Bremst auch Raten über Wochen
MAX_FALSCHE_PIN = 10
MAX_FRAGEN_AM_TAG = 20


# Davon gibt es nur das Original, und darin kann der Aufnahmeort stecken: für die Familie weglassen
OHNE_VORSCHAU = (".heic", ".heif")


class NeuerZugang(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    # leer: der Link allein genügt
    pin: str = Field(default="", max_length=20)


class Pin(BaseModel):
    pin: str = Field(default="", max_length=20)


class Frage(BaseModel):
    text: str = Field(max_length=300)


class Suchanfrage(BaseModel):
    text: str = Field(max_length=200)


def pin_hash(pin: str) -> str:
    """Geprüft und gehasht. Leer bleibt leer: Zugang ohne PIN."""
    pin = pin.strip()
    if not pin:
        return ""
    if not re.fullmatch(r"[0-9]{4,8}", pin):
        raise HTTPException(422, "Die PIN braucht 4 bis 8 Ziffern.")
    if len(set(pin)) == 1 or pin in "0123456789" or pin in "9876543210":
        raise HTTPException(422, "Diese PIN ist zu leicht zu erraten.")
    return auth.hash_passwort(pin)


def kennung(token: str) -> str:
    """Steht in der Geschichte neben dem Namen. Anders als die laufende Nummer passt sie auch nach einem
    Neuaufbau der Datenbank nie auf jemand anderen, und der Link lässt sich daraus nicht ablesen."""
    return auth.token_hash(token)[:16]


def _zugaenge(db: DB, user: str) -> list:
    return db.all("SELECT id, name, token FROM familienzugaenge WHERE user=? AND entfernt=0 ORDER BY name COLLATE NOCASE, id", user)


def freigabe_lesen(db: DB, user: str) -> Callable[[str | None, list[str]], dict]:
    """Macht aus Freigabe und Kennungen die Angaben für die Oberfläche. Entfernte Zugänge fallen weg."""
    alle = [(kennung(z["token"]), {"id": z["id"], "name": z["name"]}) for z in _zugaenge(db, user)]
    tot = nachlass.eingetreten(db, user)

    def lesen(freigabe: str | None, kennungen: list[str]) -> dict:
        fuer = [z for k, z in alle if k in kennungen]
        spaeter = freigabe == "nach-meinem-tod"
        if spaeter:
            freigabe = "personen" if kennungen else "familie"
        if freigabe == "personen" and not fuer:
            freigabe = "privat"
        return {
            "freigabe": freigabe or "privat",
            "fuer": fuer if freigabe == "personen" else [],
            # erst nach dem Tod; danach ist es eine gewöhnliche Freigabe
            "spaeter": spaeter and not tot and freigabe != "privat",
        }

    return lesen


def freigabe_eintraege(db: DB, user: str, ids: list[int]) -> list[dict]:
    """Was dafür in der Geschichte steht. Unbekannte und entfernte Zugänge fehlen."""
    return [{"name": z["name"], "zugang": kennung(z["token"])} for z in _zugaenge(db, user) if z["id"] in ids]


@dataclass
class Helfer:
    """Was schon in app.py steht und hier gebraucht wird."""

    aktueller_user: Callable
    finde: Callable[[str, str], tuple[Path, StoryFile]]
    datei_in: Callable[[Path, StoryFile, str], Path]
    gedrosselt: Callable[[Request], bool]
    fehlversuch: Callable[[Request], None]


def router(s: Settings, db: DB, konto: Konto, h: Helfer) -> APIRouter:
    r = APIRouter()
    aktueller_user = h.aktueller_user

    # --- Für den Erzähler: Zugänge und Fragen verwalten ---------------------------

    def zugang_zeile(z) -> dict:
        return {
            "id": z["id"],
            "name": z["name"],
            "token": z["token"],
            "erstellt": z["erstellt"],
            "zuletzt": z["zuletzt"],
            "pin": bool(z["pin_hash"]),
            "gesperrt": z["fehlversuche"] >= MAX_FALSCHE_PIN,
        }

    def eigener_zugang(zid: int, user: str):
        z = db.one("SELECT * FROM familienzugaenge WHERE id=? AND user=? AND entfernt=0", zid, user)
        if z is None:
            raise HTTPException(404, "Zugang nicht gefunden")
        return z

    @r.get("/api/zugaenge")
    def zugaenge(user: str = Depends(aktueller_user)):
        zeilen = db.all("SELECT * FROM familienzugaenge WHERE user=? AND entfernt=0 ORDER BY name COLLATE NOCASE, id", user)
        return [zugang_zeile(z) for z in zeilen]

    @r.post("/api/zugaenge", status_code=201)
    def zugang_anlegen(daten: NeuerZugang, user: str = Depends(aktueller_user)):
        name = " ".join(daten.name.split())
        if not name:
            raise HTTPException(422, "Der Name fehlt.")
        pin = pin_hash(daten.pin)
        with db.conn() as c:
            zid = c.execute(
                "INSERT INTO familienzugaenge (user, token, name, pin_hash) VALUES (?,?,?,?)",
                (user, secrets.token_urlsafe(18), name, pin),
            ).lastrowid
        return zugang_zeile(eigener_zugang(zid, user))

    @r.post("/api/zugaenge/{zid}/pin")
    def zugang_neue_pin(zid: int, daten: Pin, user: str = Depends(aktueller_user)):
        """Neue PIN oder keine mehr: hebt eine Sperre auf und meldet alle Geräte dieser Person ab."""
        eigener_zugang(zid, user)
        db.run("UPDATE familienzugaenge SET pin_hash=?, fehlversuche=0 WHERE id=?", pin_hash(daten.pin), zid)
        db.run("DELETE FROM familiensitzungen WHERE zugang_id=?", zid)
        return zugang_zeile(eigener_zugang(zid, user))

    @r.delete("/api/zugaenge/{zid}")
    def zugang_entfernen(zid: int, user: str = Depends(aktueller_user)):
        eigener_zugang(zid, user)
        db.run("UPDATE familienzugaenge SET entfernt=1 WHERE id=?", zid)
        db.run("DELETE FROM familiensitzungen WHERE zugang_id=?", zid)
        return {"ok": True}

    @r.get("/api/familienfragen")
    def familienfragen(user: str = Depends(aktueller_user)):
        def liste(status: str) -> list[dict]:
            return [
                dict(f)
                for f in db.all(
                    # zugang_id fehlt, wenn es den Zugang nicht mehr gibt
                    "SELECT f.id, f.name, f.text, f.erstellt, z.id AS zugang_id FROM familienfragen f "
                    "LEFT JOIN familienzugaenge z ON z.id=f.zugang_id AND z.entfernt=0 "
                    "WHERE f.user=? AND f.status=? ORDER BY f.erstellt, f.id",
                    user, status,
                )
            ]

        return {"offen": liste("offen"), "weggelegt": liste("weggelegt")}

    def umstellen(fid: int, user: str, von: str, nach: str) -> dict:
        if not db.run(
            "UPDATE familienfragen SET status=? WHERE id=? AND user=? AND status=?", nach, fid, user, von
        ).rowcount:
            raise HTTPException(404, "Frage nicht gefunden")
        return familienfragen(user)

    @r.post("/api/familienfragen/{fid}/weglegen")
    def frage_weglegen(fid: int, user: str = Depends(aktueller_user)):
        return umstellen(fid, user, "offen", "weggelegt")

    @r.post("/api/familienfragen/{fid}/vorlegen")
    def frage_vorlegen(fid: int, user: str = Depends(aktueller_user)):
        return umstellen(fid, user, "weggelegt", "offen")

    # --- Für die Familie: anmelden ------------------------------------------------

    def zugang_von(request: Request):
        """Der angemeldete Zugang. Das Anmelde-Cookie des Erzählers zählt hier nicht und umgekehrt."""
        token = request.cookies.get(COOKIE)
        if token:
            z = db.one(
                "SELECT z.* FROM familiensitzungen f JOIN familienzugaenge z ON z.id=f.zugang_id "
                "WHERE f.token_hash=? AND f.ablauf>? AND z.entfernt=0",
                auth.token_hash(token), time.time(),
            )
            if z is not None:
                return z
        raise HTTPException(401, "Nicht angemeldet")

    def zugang_zum_link(token: str, request: Request):
        if h.gedrosselt(request):
            raise HTTPException(429, "Zu viele Versuche. Bitte später noch einmal.")
        z = db.one("SELECT * FROM familienzugaenge WHERE token=?", token) if 20 <= len(token) <= 64 else None
        if z is None:
            h.fehlversuch(request)
            raise HTTPException(404, "Diesen Link gibt es nicht.")
        if z["entfernt"]:
            raise HTTPException(410, "Dieser Link gilt nicht mehr.")
        return z

    @r.get("/api/familie/zugang/{token}")
    def zugang_zeigen(token: str, request: Request):
        z = zugang_zum_link(token, request)
        try:
            angemeldet = zugang_von(request)["id"] == z["id"]
        except HTTPException:
            angemeldet = False
        return {"von": konto.anzeigename, "name": z["name"], "pin": bool(z["pin_hash"]), "angemeldet": angemeldet,
                "fragen": not nachlass.eingetreten(db, z["user"])}

    @r.post("/api/familie/zugang/{token}/anmelden")
    def familie_anmelden(token: str, daten: Pin, request: Request, response: Response):
        z = zugang_zum_link(token, request)
        if z["pin_hash"]:
            # Erst zählen, dann prüfen: so bringen auch viele gleichzeitige Anfragen keine Extraversuche
            if not db.run(
                "UPDATE familienzugaenge SET fehlversuche=fehlversuche+1 WHERE id=? AND fehlversuche<?",
                z["id"], MAX_FALSCHE_PIN,
            ).rowcount:
                raise HTTPException(423, f"Zu oft die falsche PIN. Bitte {konto.anzeigename} um eine neue.")
            if not auth.pruefe_passwort(daten.pin.strip(), z["pin_hash"]):
                raise HTTPException(403, "Die PIN stimmt nicht.")
        db.run("UPDATE familienzugaenge SET fehlversuche=0, zuletzt=? WHERE id=?", time.time(), z["id"])
        sitzung = secrets.token_urlsafe(32)
        dauer = auth.SITZUNG_TAGE * 86400
        db.run("DELETE FROM familiensitzungen WHERE ablauf<?", time.time())
        db.run("INSERT INTO familiensitzungen VALUES (?,?,?)", auth.token_hash(sitzung), z["id"], time.time() + dauer)
        response.set_cookie(
            COOKIE, sitzung, max_age=dauer, path="/api/familie", httponly=True, samesite="lax",
            secure=auth.cookie_sicher(s.cookie_secure, request.url.scheme),
        )
        return {"ok": True}

    # --- Für die Familie: lesen ---------------------------------------------------

    def frei_werte(z) -> tuple:
        return nachlass.eingetreten(db, z["user"]), kennung(z["token"])

    def finde_frei(gid: str, z) -> tuple[Path, StoryFile]:
        """Nur für diesen Zugang freigegebene Geschichten. Andere sehen aus wie nicht vorhandene."""
        ordner, sf = h.finde(gid, z["user"])
        freigabe, fuer = sf.meta.get("freigabe"), freigegeben_fuer(sf.meta)
        if freigabe == "nach-meinem-tod" and nachlass.eingetreten(db, z["user"]):
            freigabe = "personen" if fuer else "familie"
        if freigabe != "familie" and not (freigabe == "personen" and kennung(z["token"]) in fuer):
            raise HTTPException(404, "Geschichte nicht gefunden")
        return ordner, sf

    def bild(gid: str, datei: str | None, g: int = 400) -> str | None:
        return f"/api/familie/geschichten/{gid}/vorschau/{datei}?g={g}" if datei and not datei.endswith(OHNE_VORSCHAU) else None

    @r.get("/api/familie/geschichten")
    def familie_liste(z=Depends(zugang_von)):
        db.run("UPDATE familienzugaenge SET zuletzt=? WHERE id=?", time.time(), z["id"])
        return [
            {
                "id": g["id"],
                "titel": g["titel"],
                "passiert": g["passiert"],
                "kategorie": g["kategorie"],
                "titelbild": bild(g["id"], g["titelbild"]),
            }
            for g in db.all(
                f"SELECT id, titel, passiert, kategorie, titelbild FROM geschichten g WHERE user=? AND {FREI_SQL} "
                "ORDER BY passiert IS NULL, passiert, erstellt",
                z["user"], *frei_werte(z),
            )
        ]

    @r.post("/api/familie/suche")
    def familie_suche(daten: Suchanfrage, z=Depends(zugang_von)):
        gesucht = suche.woerter(daten.text)
        raus = {}
        for g in db.all(
            f"SELECT id, suchfelder FROM geschichten g WHERE user=? AND {FREI_SQL}", z["user"], *frei_werte(z)
        ):
            if t := suche.treffer(json.loads(g["suchfelder"]), gesucht):
                raus[g["id"]] = t
        return raus

    @r.get("/api/familie/geschichten/{gid}")
    def familie_geschichte(gid: str, z=Depends(zugang_von)):
        ordner, sf = finde_frei(gid, z)
        m = sf.meta
        basis = f"/api/familie/geschichten/{gid}"
        aufnahmen = []
        for a in sf.aufnahmen:
            if not isinstance(a, dict) or not a.get("datei"):
                continue
            vtt = Path(a["datei"]).stem + ".vtt"
            aufnahmen.append(
                {
                    "datei": a["datei"],
                    "typ": a.get("typ", "audio"),
                    "von": konto.anzeigename if a.get("von") == z["user"] else a.get("von"),
                    "aufgenommen": a.get("aufgenommen"),
                    "nachfrage": a.get("nachfrage"),
                    "text": sf.erzaehlt(a["datei"]),
                    "url": f"{basis}/dateien/{a['datei']}",
                    "vtt": f"{basis}/dateien/{vtt}" if (ordner / vtt).exists() else None,
                }
            )
        return {
            "id": gid,
            "titel": m.get("titel"),
            "passiert": m.get("passiert"),
            "frage": m.get("frage"),
            "gefragt_von": m.get("gefragt_von"),
            "kategorie": m.get("kategorie") or None,
            "tags": tags_aufraeumen(m.get("tags")),
            "personen": namen_liste(m.get("personen")),
            "orte": namen_liste(m.get("orte")),
            "aufnahmen": aufnahmen,
            # Nur verkleinerte Fotos, die enthalten keinen Aufnahmeort
            "fotos": [
                {
                    "datei": f["datei"],
                    "beschreibung": f.get("beschreibung") or "",
                    "aufgenommen": f.get("aufgenommen"),
                    "vorschau": bild(gid, f["datei"]),
                    "gross": bild(gid, f["datei"], 1600),
                }
                for f in fotos_von(sf)
                if not f["datei"].endswith(OHNE_VORSCHAU)
            ],
        }

    @r.get("/api/familie/geschichten/{gid}/dateien/{datei}")
    def familie_datei(gid: str, datei: str, z=Depends(zugang_von)):
        ordner, sf = finde_frei(gid, z)
        if datei in {f["datei"] for f in fotos_von(sf)}:
            raise HTTPException(404, "Datei nicht gefunden")
        pfad = h.datei_in(ordner, sf, datei)
        # no-cache: nach dem Zurücknehmen einer Freigabe fragt der Browser wieder nach
        return FileResponse(
            pfad, media_type="text/vtt" if pfad.suffix == ".vtt" else None, headers={"Cache-Control": "private, no-cache"}
        )

    @r.get("/api/familie/geschichten/{gid}/vorschau/{datei}")
    def familie_foto(gid: str, datei: str, g: int = 400, z=Depends(zugang_von)):
        ordner, sf = finde_frei(gid, z)
        if g not in fotos.GROESSEN or datei not in {f["datei"] for f in fotos_von(sf)}:
            raise HTTPException(404, "Foto nicht gefunden")
        original = h.datei_in(ordner, sf, datei)
        klein = fotos.vorschau(original, s.daten / "vorschau" / gid / f"{datei}-{g}.jpg", g)
        if klein == original:
            # Ließ sich nicht verkleinern: das Original bleibt hier, siehe OHNE_VORSCHAU
            raise HTTPException(404, "Foto nicht gefunden")
        return FileResponse(klein, headers={"Cache-Control": "private, no-cache"})

    # --- Für die Familie: Fragen stellen --------------------------------------------

    @r.get("/api/familie/fragen")
    def familie_fragen(z=Depends(zugang_von)):
        """Die eigenen Fragen. Ob eine weggelegt oder nur privat beantwortet ist, steht hier nicht."""
        return [
            dict(f)
            for f in db.all(
                "SELECT f.id, f.text, f.erstellt, g.id AS geschichte_id, g.titel FROM familienfragen f "
                f"LEFT JOIN geschichten g ON g.id=f.geschichte_id AND g.user=f.user AND {FREI_SQL} "
                "WHERE f.zugang_id=? ORDER BY f.erstellt DESC, f.id DESC",
                *frei_werte(z), z["id"],
            )
        ]

    @r.post("/api/familie/fragen", status_code=201)
    def familie_fragt(daten: Frage, z=Depends(zugang_von)):
        if nachlass.eingetreten(db, z["user"]):
            raise HTTPException(410, f"{konto.anzeigename} kann keine Fragen mehr beantworten.")
        text = " ".join(daten.text.split())
        if len(text) < 3:
            raise HTTPException(422, "Die Frage ist leer.")
        heute = db.one(
            "SELECT count(*) n FROM familienfragen WHERE zugang_id=? AND erstellt>?", z["id"], time.time() - 86400
        )["n"]
        if heute >= MAX_FRAGEN_AM_TAG:
            raise HTTPException(429, "Für heute sind das genug Fragen. Morgen geht es weiter.")
        db.run(
            "INSERT INTO familienfragen (user, zugang_id, name, text) VALUES (?,?,?,?)",
            z["user"], z["id"], z["name"], text,
        )
        push.im_hintergrund(push.senden, db, z["user"], "Neue Frage", f"{z['name']} hat dir in SaveMyBrain eine Frage gestellt.")
        return familie_fragen(z)

    return r
