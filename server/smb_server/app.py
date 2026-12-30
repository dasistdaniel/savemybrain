"""SaveMyBrain-Server (Phase 1: ein Nutzer)."""

from __future__ import annotations

import datetime as dt
import hmac
import json
import logging
import mimetypes
import secrets
import threading
import time
from collections import Counter
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Body, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from smb_shared import Archive, StoryFile
from smb_shared.slug import slugify
from smb_shared.verzeichnis import ARTEN as VERZEICHNIS_ARTEN, namen_liste

# Verwandtschaftswörter kennt Whisper, die gehören nicht in den Namenshinweis
VERWANDTE = {"mutter", "vater", "oma", "opa", "großmutter", "großvater", "bruder", "schwester", "onkel", "tante"}
from smb_shared.archive import (
    FRIST_TAGE,
    GESCHICHTE,
    PAPIERKORB,
    TAGEBUCH,
    frei_ab,
    fotos_von,
    freigegeben_fuer,
    namen_aufraeumen,
    nur_zuhause,
    tags_aufraeumen,
    whisper_hinweis,
)

from . import auth, familie, fotos, nachlass, push, suche, tus
from . import konto as kontodatei
from .config import Settings
from .db import DB
from . import fragen as fragenkatalog
from .fragen import Abschnitt, Frage, frage_des_tages, kategorien, lade_fragen
from .index import aus_index_entfernen, index_story, reindex_all

log = logging.getLogger("smb_server")

AUFTRAG_TIMEOUT = 2 * 3600
MAX_VERSUCHE = 3
WIEDERHOLEN_NACH = 600


class Anmeldung(BaseModel):
    passwort: str


class Einrichtung(BaseModel):
    code: str
    name: str = Field(min_length=1, max_length=60)
    passwort: str = Field(min_length=8, max_length=200)


class Profil(BaseModel):
    anzeigename: str | None = Field(default=None, min_length=1, max_length=60)


class PasswortAendern(BaseModel):
    alt: str
    neu: str = Field(min_length=8, max_length=200)


MAX_ANTWORTEN = 20


class NeueEinladung(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    frage: str = Field(min_length=1, max_length=500)
    geschichte_id: str | None = None
    tage: int = Field(default=60, ge=1, le=365)


class GastAntwort(BaseModel):
    upload_id: str
    name: str | None = Field(default=None, max_length=60)
    zustimmung: bool = False


class NeueGeschichte(BaseModel):
    upload_id: str
    titel: str = Field(default="", max_length=200)
    passiert: str | None = None
    frage: str | None = Field(default=None, max_length=500)
    kategorie: str | None = Field(default=None, max_length=100)
    tags: list[str] = Field(default_factory=list, max_length=50)
    freigabe: str = "privat"
    # Zugänge aus der Familie, nur bei freigabe "personen"
    fuer: list[int] = Field(default_factory=list, max_length=200)
    # erst nach dem Tod des Erzählers, siehe nachlass.py
    spaeter: bool = False
    # Antwort auf eine Frage aus der Familie
    familienfrage: int | None = None


class KatalogFrage(BaseModel):
    text: str = Field(max_length=2000)
    zuerst: bool = False


class KatalogAbschnitt(BaseModel):
    name: str = Field(max_length=200)
    fragen: list[KatalogFrage] = Field(default_factory=list, max_length=fragenkatalog.MAX_FRAGEN)


class Katalog(BaseModel):
    abschnitte: list[KatalogAbschnitt] = Field(max_length=200)


class KatalogImport(BaseModel):
    text: str = Field(max_length=1_000_000)
    # pruefen: nur nachsehen, was drin ist
    modus: Literal["pruefen", "ergaenzen", "ersetzen"]


class NeueAufnahme(BaseModel):
    upload_id: str


class NeuesFoto(BaseModel):
    upload_id: str
    beschreibung: str = Field(default="", max_length=1000)


class FotoAenderung(BaseModel):
    beschreibung: str = Field(default="", max_length=1000)


class Suchanfrage(BaseModel):
    text: str = Field(max_length=200)


class Loeschen(BaseModel):
    # Beides nur vor Ablauf der Frist nötig
    bestaetigung: str = Field(default="", max_length=50)
    passwort: str = Field(default="", max_length=200)


class Abschrift(BaseModel):
    text: str = Field(max_length=500_000)


class Namen(BaseModel):
    namen: list[str] = Field(max_length=500)


class Aenderung(BaseModel):
    titel: str | None = Field(default=None, max_length=200)
    passiert: str | None = None
    orte: list[str] | None = None
    personen: list[str] | None = None
    freigabe: str | None = None
    fuer: list[int] = Field(default_factory=list, max_length=200)
    # erst nach dem Tod des Erzählers, siehe nachlass.py
    spaeter: bool = False
    kategorie: str | None = Field(default=None, max_length=100)
    tags: list[str] | None = Field(default=None, max_length=50)
    # an kein fremdes Sprachmodell schicken
    nur_zuhause: bool | None = None


class Ergebnis(BaseModel):
    sprache: str | None = None
    segmente: list[dict] = Field(default_factory=list)
    # nur bei Aufträgen der Art "tags"
    kategorie: str | None = None
    tags: list[str] = Field(default_factory=list)
    # nur bei Aufträgen der Art "personen"
    personen: list[str] = Field(default_factory=list, max_length=40)
    orte: list[str] = Field(default_factory=list, max_length=40)


class Eintrag(BaseModel):
    name: str | None = Field(default=None, max_length=60)
    auch: list[str] | None = Field(default=None, max_length=40)
    beziehung: str | None = Field(default=None, max_length=200)
    lebensdaten: str | None = Field(default=None, max_length=200)
    notiz: str | None = Field(default=None, max_length=20000)


class Zusammenfuehren(BaseModel):
    nach: str = Field(min_length=1, max_length=60)


class Fehler(BaseModel):
    fehler: str = ""


FREIGABEN = {"privat", "familie", "personen"}


def create_app(s: Settings) -> FastAPI:
    archiv = Archive(s.archiv)
    db = DB(s.daten / "index.sqlite")
    # Name, Passwort, Profil: aus daten/konto.json, bei bestehenden Installationen aus der .env
    konto = kontodatei.laden(s.daten, s.user, s.anzeigename, s.passwort_hash)
    # Was der Worker zuletzt über sich gemeldet hat (nur im Speicher, kommt mit der nächsten Abfrage wieder)
    worker_stand: dict = {"zeit": None, "abschrift": None, "ki": None}
    drossel = auth.Drossel()
    # Zusätzlich über alle Adressen: bremst Raten von vielen Adressen aus
    alle_drossel = auth.Drossel(max_versuche=100, fenster=3600)
    stopp = threading.Event()

    def rescan_schleife():
        while not stopp.wait(s.rescan_sekunden):
            try:
                reindex_all(db, archiv)
                alt = time.time() - 7 * 86400
                for row in db.all("SELECT id FROM uploads WHERE erstellt < ?", alt):
                    tus.upload_pfad(s.daten, row["id"]).unlink(missing_ok=True)
                    db.run("DELETE FROM uploads WHERE id=?", row["id"])
            except Exception:
                pass
            try:
                nachlass.alle_benachrichtigen(db)
            except Exception:
                log.exception("Benachrichtigung zum Nachlass-Code fehlgeschlagen")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not konto.eingerichtet:
            code = kontodatei.einrichtungscode(s.daten)
            print(
                f"\n  SaveMyBrain ist noch nicht eingerichtet.\n"
                f"  Im Browser öffnen und diesen Einrichtungscode eingeben: {code}\n",
                flush=True,
            )
        archiv.ensure_readme()
        reindex_all(db, archiv)
        t = threading.Thread(target=rescan_schleife, daemon=True)
        t.start()
        yield
        stopp.set()

    app = FastAPI(title="SaveMyBrain", lifespan=lifespan, docs_url=None, redoc_url=None)

    # --- Anmeldung ------------------------------------------------------------

    def aktueller_user(request: Request) -> str:
        token = request.cookies.get(auth.COOKIE)
        if token:
            row = db.one(
                "SELECT user FROM sitzungen WHERE token_hash=? AND ablauf>?", auth.token_hash(token), time.time()
            )
            if row:
                return row["user"]
        if user := nachlass.verwalter_von(db, request):
            if not nachlass.verwalter_darf(request):
                raise HTTPException(403, "Das kann nur der Erzähler.")
            request.state.verwalter = True
            return user
        raise HTTPException(401, "Nicht angemeldet")

    def ist_verwalter(request: Request) -> bool:
        return getattr(request.state, "verwalter", False)

    def worker(request: Request) -> None:
        kopf = request.headers.get("Authorization", "")
        if not hmac.compare_digest(kopf, f"Bearer {s.worker_token}"):
            raise HTTPException(401, "Falsches Token")

    def adresse_von(request: Request) -> str:
        """Den letzten Eintrag in X-Forwarded-For setzt der Proxy (tailscale serve) selbst.
        Die Einträge davor kann jeder mitschicken, darum zählen sie nicht."""
        weitergeleitet = request.headers.get("X-Forwarded-For", "")
        if weitergeleitet.strip():
            return weitergeleitet.split(",")[-1].strip()
        return request.client.host if request.client else "?"

    def gedrosselt(request: Request) -> bool:
        return drossel.gesperrt(adresse_von(request)) or alle_drossel.gesperrt("alle")

    def fehlversuch(request: Request) -> None:
        drossel.fehlschlag(adresse_von(request))
        alle_drossel.fehlschlag("alle")

    @app.post("/api/anmelden")
    def anmelden(daten: Anmeldung, request: Request, response: Response):
        if gedrosselt(request):
            raise HTTPException(429, "Zu viele Versuche. Bitte später noch einmal.")
        if not konto.eingerichtet:
            raise HTTPException(409, "SaveMyBrain ist noch nicht eingerichtet.")
        if not auth.pruefe_passwort(daten.passwort, konto.passwort_hash):
            fehlversuch(request)
            raise HTTPException(401, "Passwort falsch")
        sitzung_starten(request, response)
        return {"user": konto.user, "anzeigename": konto.anzeigename}

    def sitzung_starten(request: Request, response: Response) -> None:
        token = secrets.token_urlsafe(32)
        ablauf = time.time() + auth.SITZUNG_TAGE * 86400
        db.run("INSERT INTO sitzungen VALUES (?,?,?)", auth.token_hash(token), konto.user, ablauf)
        db.run("DELETE FROM sitzungen WHERE ablauf<?", time.time())
        response.set_cookie(
            auth.COOKIE,
            token,
            max_age=auth.SITZUNG_TAGE * 86400,
            httponly=True,
            samesite="lax",
            secure=auth.cookie_sicher(s.cookie_secure, request.url.scheme),
        )

    # --- Ersteinrichtung und Profil -------------------------------------------

    @app.get("/api/einrichtung")
    def einrichtung_noetig():
        return {"noetig": not konto.eingerichtet}

    @app.post("/api/einrichtung")
    def einrichten(daten: Einrichtung, request: Request, response: Response):
        if konto.eingerichtet:
            raise HTTPException(409, "SaveMyBrain ist schon eingerichtet.")
        if gedrosselt(request):
            raise HTTPException(429, "Zu viele Versuche. Bitte später noch einmal.")
        richtig = kontodatei.einrichtungscode(s.daten)
        if not hmac.compare_digest(daten.code.strip().upper().encode(), richtig.encode()):
            fehlversuch(request)
            raise HTTPException(403, "Der Einrichtungscode stimmt nicht. Er steht im Log der App.")
        name = " ".join(daten.name.split())
        konto.user = slugify(name, 30)
        konto.anzeigename = name
        konto.passwort_hash = auth.hash_passwort(daten.passwort)
        kontodatei.speichern(s.daten, konto)
        kontodatei.code_entfernen(s.daten)
        sitzung_starten(request, response)
        return {"user": konto.user, "anzeigename": konto.anzeigename}

    @app.get("/api/profil")
    def profil_lesen(user: str = Depends(aktueller_user)):
        return {
            "anzeigename": konto.anzeigename,
            # Kommen Name und Passwort aus der .env, lassen sie sich hier nicht ändern
            "aus_env": konto.aus_env,
        }

    @app.put("/api/profil")
    def profil_speichern(daten: Profil, user: str = Depends(aktueller_user)):
        if daten.anzeigename and not konto.aus_env:
            konto.anzeigename = " ".join(daten.anzeigename.split())
        kontodatei.speichern(s.daten, konto)
        return profil_lesen(user)

    @app.post("/api/passwort")
    def passwort_aendern(daten: PasswortAendern, request: Request, user: str = Depends(aktueller_user)):
        if konto.aus_env:
            raise HTTPException(409, "Das Passwort steht in der .env und lässt sich nur dort ändern.")
        if gedrosselt(request):
            raise HTTPException(429, "Zu viele Versuche. Bitte später noch einmal.")
        if not auth.pruefe_passwort(daten.alt, konto.passwort_hash):
            fehlversuch(request)
            raise HTTPException(403, "Das bisherige Passwort stimmt nicht.")
        konto.passwort_hash = auth.hash_passwort(daten.neu)
        kontodatei.speichern(s.daten, konto)
        # Alle anderen Sitzungen abmelden (z. B. ein verlorenes Handy)
        aktuell = auth.token_hash(request.cookies.get(auth.COOKIE, ""))
        db.run("DELETE FROM sitzungen WHERE token_hash != ?", aktuell)
        return {"ok": True}

    @app.post("/api/abmelden")
    def abmelden(request: Request, response: Response):
        token = request.cookies.get(auth.COOKIE)
        if token:
            db.run("DELETE FROM sitzungen WHERE token_hash=?", auth.token_hash(token))
        if token := request.cookies.get(nachlass.COOKIE):
            db.run("DELETE FROM nachlasssitzungen WHERE token_hash=?", auth.token_hash(token))
        response.delete_cookie(auth.COOKIE)
        response.delete_cookie(nachlass.COOKIE, path="/api")
        return {"ok": True}

    @app.get("/api/ich")
    def ich(request: Request, user: str = Depends(aktueller_user)):
        offen = db.one(
            "SELECT count(*) n FROM auftraege a JOIN geschichten g ON g.id=a.geschichte_id "
            "WHERE g.user=? AND a.art='abschrift' AND a.status IN ('offen','laeuft')",
            user,
        )["n"]
        st = nachlass.stand(db, user)
        return {
            "user": user, "anzeigename": konto.anzeigename, "abschriften_offen": offen,
            "verwalter": ist_verwalter(request),
            # Läuft die Wartezeit, oder ist sie schon um? Dann warnt jede Seite
            "nachlass": {"frei_ab": st["frei_ab"], "frei": st["frei"]} if st["ausgeloest"] else None,
        }

    # --- Einladungen ------------------------------------------------------------
    # Ein Freund bekommt einen geheimen Link mit einer Frage. Ohne Konto kann er damit
    # nur diese Frage sehen und Antworten hochladen, sonst nichts.

    def gueltige_einladung(token: str, request: Request):
        if gedrosselt(request):
            raise HTTPException(429, "Zu viele Versuche. Bitte später noch einmal.")
        row = db.one("SELECT * FROM einladungen WHERE token=?", token) if 20 <= len(token) <= 64 else None
        if row is None:
            fehlversuch(request)
            raise HTTPException(404, "Diese Einladung gibt es nicht.")
        if row["widerrufen"] or row["gueltig_bis"] < time.time():
            raise HTTPException(410, "Diese Einladung gilt nicht mehr.")
        return row

    def hochlader(request: Request) -> tuple[str, int | None]:
        token = request.headers.get("X-Einladung")
        if token:
            row = gueltige_einladung(token, request)
            if row["antworten"] >= MAX_ANTWORTEN:
                raise HTTPException(429, "Für diese Einladung sind genug Antworten da.")
            return row["user"], row["id"]
        return aktueller_user(request), None

    app.include_router(tus.router(db, s.daten, s.max_upload, hochlader))

    def einladung_zeile(r) -> dict:
        g = db.one("SELECT titel FROM geschichten WHERE id=?", r["geschichte_id"]) if r["geschichte_id"] else None
        return {
            "id": r["id"],
            "token": r["token"],
            "name": r["name"],
            "frage": r["frage"],
            "geschichte_id": r["geschichte_id"],
            "geschichte_titel": g["titel"] if g else None,
            "erstellt": r["erstellt"],
            "gueltig_bis": r["gueltig_bis"],
            "aktiv": not r["widerrufen"] and r["gueltig_bis"] >= time.time(),
            "antworten": r["antworten"],
            "zuletzt": r["zuletzt"],
        }

    @app.get("/api/einladungen")
    def einladungen(geschichte_id: str | None = None, user: str = Depends(aktueller_user)):
        sql = "SELECT * FROM einladungen WHERE user=?" + (" AND geschichte_id=?" if geschichte_id else "")
        rows = db.all(sql + " ORDER BY erstellt DESC, id DESC", user, *([geschichte_id] if geschichte_id else []))
        return [einladung_zeile(r) for r in rows]

    @app.post("/api/einladungen", status_code=201)
    def einladen(daten: NeueEinladung, user: str = Depends(aktueller_user)):
        if daten.geschichte_id:
            finde(daten.geschichte_id, user)
        name, frage = " ".join(daten.name.split()), " ".join(daten.frage.split())
        if not name or not frage:
            raise HTTPException(422, "Name und Frage fehlen")
        token = secrets.token_urlsafe(18)
        with db.conn() as c:
            cur = c.execute(
                "INSERT INTO einladungen (user, token, name, frage, geschichte_id, gueltig_bis) VALUES (?,?,?,?,?,?)",
                (user, token, name, frage, daten.geschichte_id, time.time() + daten.tage * 86400),
            )
            neu = cur.lastrowid
        return einladung_zeile(db.one("SELECT * FROM einladungen WHERE id=?", neu))

    @app.post("/api/einladungen/{eid}/widerrufen")
    def einladung_widerrufen(eid: int, user: str = Depends(aktueller_user)):
        if db.one("SELECT id FROM einladungen WHERE id=? AND user=?", eid, user) is None:
            raise HTTPException(404, "Einladung nicht gefunden")
        db.run("UPDATE einladungen SET widerrufen=1 WHERE id=?", eid)
        return einladung_zeile(db.one("SELECT * FROM einladungen WHERE id=?", eid))

    @app.get("/api/einladung/{token}")
    def einladung_ansehen(token: str, request: Request):
        r = gueltige_einladung(token, request)
        return {"von": konto.anzeigename, "name": r["name"], "frage": r["frage"], "antworten": r["antworten"]}

    @app.post("/api/einladung/{token}/antwort", status_code=201)
    def einladung_beantworten(token: str, daten: GastAntwort, request: Request):
        r = gueltige_einladung(token, request)
        if not daten.zustimmung:
            raise HTTPException(422, "Ohne Zustimmung kann die Aufnahme nicht ins Archiv.")
        up = db.one("SELECT * FROM uploads WHERE id=? AND einladung_id=?", daten.upload_id, r["id"])
        if up is None:
            raise HTTPException(404, "Upload nicht gefunden")
        quelle, mime = upload_uebernehmen(daten.upload_id, r["user"])
        if not mime.startswith(("audio/", "video/")):
            raise HTTPException(415, "Bitte eine Ton- oder Videoaufnahme.")
        name = " ".join((daten.name or "").split())[:60] or r["name"]
        heute = dt.date.today().isoformat()
        zusatz = {"gast": True, "einladung": r["id"], "zustimmung": heute}
        with archiv.lock:
            ordner = None
            if r["geschichte_id"]:
                try:
                    ordner, _ = finde(r["geschichte_id"], r["user"])
                except HTTPException:
                    ordner = None  # Geschichte gibt es nicht mehr: neue anlegen
            if ordner is None:
                ordner = archiv.create_story(r["user"], f"{name}: {r['frage']}"[:200], frage=r["frage"])
                # Was Gäste erzählen, geht an kein fremdes Sprachmodell
                archiv.update_meta(ordner, r["user"], nur_zuhause=True)
            archiv.add_recording(ordner, quelle, mime, name, name, zusatz=zusatz)
            db.run("DELETE FROM uploads WHERE id=?", daten.upload_id)
            gid = index_story(db, archiv, r["user"], ordner)
        db.run(
            "UPDATE einladungen SET antworten=antworten+1, zuletzt=?, geschichte_id=? WHERE id=?",
            time.time(), gid, r["id"],
        )
        push.im_hintergrund(push.senden, db, r["user"], "Neue Antwort", f"{name} hat in SaveMyBrain auf deine Einladung geantwortet.")
        return {"ok": True, "antworten": r["antworten"] + 1}

    # --- Fragen ---------------------------------------------------------------

    def beantwortet(user: str) -> set[str]:
        return {r["frage"] for r in db.all("SELECT frage FROM geschichten WHERE user=? AND frage IS NOT NULL", user)}

    def eigener_katalog(user: str) -> Path:
        return archiv.root / user / fragenkatalog.DATEI

    def abschnitte_von(user: str) -> list[Abschnitt]:
        """Der eigene Katalog, sonst der mitgelieferte."""
        pfad = eigener_katalog(user)
        if pfad.exists():
            try:
                return fragenkatalog.lesen(pfad.read_text(encoding="utf-8"))
            except ValueError as e:
                # Von Hand verändert und nicht lesbar: Datei liegen lassen, App läuft weiter
                log.warning("%s ist nicht lesbar (%s), nehme den mitgelieferten Katalog", pfad, e)
        return fragenkatalog.gliedern(lade_fragen(s.fragen))

    def fragen_von(user: str) -> list[Frage]:
        return [f for a in abschnitte_von(user) for f in a.fragen]

    def katalog_speichern(user: str, abschnitte: list[Abschnitt]) -> None:
        pfad = eigener_katalog(user)
        pfad.parent.mkdir(parents=True, exist_ok=True)
        tmp = pfad.with_suffix(".tmp")
        tmp.write_text(fragenkatalog.schreiben(abschnitte), encoding="utf-8")
        tmp.replace(pfad)

    def katalog_in_papierkorb(user: str) -> None:
        pfad = eigener_katalog(user)
        if pfad.exists():
            korb = archiv.root / user / PAPIERKORB
            korb.mkdir(parents=True, exist_ok=True)
            pfad.replace(korb / f"fragen-{dt.datetime.now():%Y-%m-%d-%H%M%S-%f}.md")

    def katalog_antwort(user: str) -> dict:
        erledigt = beantwortet(user)
        abschnitte = abschnitte_von(user)
        da = {f.text.lower() for a in abschnitte for f in a.fragen}
        return {
            "eigener": eigener_katalog(user).exists(),
            "abschnitte": [
                {
                    "name": a.name,
                    "fragen": [{"text": f.text, "zuerst": f.zuerst, "beantwortet": f.text in erledigt} for f in a.fragen],
                }
                for a in abschnitte
            ],
            # Mitgelieferte Fragen, die im eigenen Katalog fehlen (gelöscht oder nach einem Update neu)
            "fehlende": sum(f.text.lower() not in da for f in lade_fragen(s.fragen)),
        }

    def alle_kategorien(user: str) -> list[str]:
        """Abschnitte des Katalogs und dazu, was in Geschichten noch benutzt wird (umbenannt oder gelöscht)."""
        namen = kategorien(fragen_von(user))
        benutzt = db.all(
            "SELECT DISTINCT kategorie FROM geschichten WHERE user=? AND kategorie IS NOT NULL ORDER BY kategorie", user
        )
        return namen + [r["kategorie"] for r in benutzt if r["kategorie"] and r["kategorie"] not in namen]

    def pruefe_kategorie(k: str | None, user: str) -> str | None:
        k = (k or "").strip()
        if not k:
            return None
        if k not in alle_kategorien(user):
            raise HTTPException(422, "Unbekannte Kategorie")
        return k

    def bekannte_tags(user: str) -> list[str]:
        """Alle Tags des Nutzers, die häufigsten zuerst."""
        zaehler: Counter[str] = Counter()
        for r in db.all("SELECT tags FROM geschichten WHERE user=?", user):
            zaehler.update(json.loads(r["tags"] or "[]"))
        return [t for t, _ in sorted(zaehler.items(), key=lambda x: (-x[1], x[0].lower()))]

    # --- Personen und Orte ---------------------------------------------------------

    def pruefe_art(art: str) -> str:
        if art not in VERZEICHNIS_ARTEN:
            raise HTTPException(404, "Gibt es nicht")
        return art

    def verzeichnis_liste(user: str, art: str) -> list[dict]:
        """Alle Personen (oder Orte): aus den Geschichten und aus eigenen Einträgen.
        Andere Namen („Mama“) zählen beim Hauptnamen mit. Die häufigsten zuerst."""
        eintraege = {e["name"].lower(): e | {"n": 0, "seite": True} for e in archiv.verzeichnis.alle(user, art)}
        zuordnung = archiv.verzeichnis.zuordnung(user, art)
        for r in db.all(f"SELECT {art} AS namen FROM geschichten WHERE user=?", user):
            schon: set[str] = set()
            for n in json.loads(r["namen"] or "[]"):
                haupt = zuordnung.get(n.lower(), n)
                if haupt.lower() in schon:
                    continue
                schon.add(haupt.lower())
                e = eintraege.setdefault(
                    haupt.lower(), {"name": haupt, "auch": [], "notiz": "", "n": 0, "seite": False}
                )
                e["n"] += 1
        return sorted(eintraege.values(), key=lambda e: (-e["n"], e["name"].lower()))

    def verzeichnis_detail(user: str, art: str, name: str) -> dict:
        zuordnung = archiv.verzeichnis.zuordnung(user, art)
        haupt = zuordnung.get(name.lower(), name)
        e = archiv.verzeichnis.finde(user, art, haupt) or {"name": haupt, "auch": [], "notiz": ""}
        alle_namen = {haupt.lower(), *(a.lower() for a in e["auch"])}
        haupt_von = {a: archiv.verzeichnis.zuordnung(user, a) for a in VERZEICHNIS_ARTEN}
        geschichten: list[dict] = []
        # Wer und was kommt sonst noch in denselben Geschichten vor?
        mit: dict[str, Counter] = {a: Counter() for a in VERZEICHNIS_ARTEN}
        for r in db.all(
            "SELECT id, titel, passiert, kategorie, titelbild, personen, orte FROM geschichten "
            "WHERE user=? ORDER BY passiert IS NULL, passiert, erstellt",
            user,
        ):
            namen = {a: json.loads(r[a] or "[]") for a in VERZEICHNIS_ARTEN}
            if not alle_namen & {n.lower() for n in namen[art]}:
                continue
            for a in VERZEICHNIS_ARTEN:
                mit[a].update({haupt_von[a].get(n.lower(), n) for n in namen[a]} - ({haupt} if a == art else set()))
            geschichten.append(
                {
                    "id": r["id"],
                    "titel": r["titel"],
                    "passiert": r["passiert"],
                    "kategorie": r["kategorie"],
                    "titelbild": f"/api/geschichten/{r['id']}/vorschau/{r['titelbild']}?g=400" if r["titelbild"] else None,
                }
            )
        return e | {
            "art": art,
            "name": haupt,
            "seite": bool(e.get("datei")),
            "geschichten": geschichten,
            "mit_personen": [n for n, _ in mit["personen"].most_common(12)],
            "mit_orte": [n for n, _ in mit["orte"].most_common(12)],
        }

    @app.get("/api/verzeichnis/{art}")
    def verzeichnis(art: str, user: str = Depends(aktueller_user)):
        return [
            {k: e.get(k) for k in ("name", "auch", "beziehung", "lebensdaten", "n", "seite")}
            for e in verzeichnis_liste(user, pruefe_art(art))
        ]

    @app.get("/api/verzeichnis/{art}/eintrag")
    def verzeichnis_eintrag(art: str, name: str, user: str = Depends(aktueller_user)):
        return verzeichnis_detail(user, pruefe_art(art), name)

    @app.put("/api/verzeichnis/{art}/eintrag")
    def verzeichnis_speichern(art: str, name: str, daten: Eintrag, user: str = Depends(aktueller_user)):
        try:
            e = archiv.verzeichnis.speichern(user, pruefe_art(art), name, daten.model_dump(exclude_unset=True))
        except ValueError as fehler:
            raise HTTPException(422, str(fehler))
        return verzeichnis_detail(user, art, e["name"])

    @app.post("/api/verzeichnis/{art}/eintrag/zusammenfuehren")
    def verzeichnis_zusammenfuehren(art: str, name: str, daten: Zusammenfuehren, user: str = Depends(aktueller_user)):
        nach = archiv.verzeichnis.zuordnung(user, pruefe_art(art)).get(daten.nach.lower(), daten.nach)
        try:
            e = archiv.verzeichnis.zusammenfuehren(user, art, name, nach)
        except ValueError as fehler:
            raise HTTPException(422, str(fehler))
        return verzeichnis_detail(user, art, e["name"])

    @app.get("/api/kategorien")
    def kategorien_liste(user: str = Depends(aktueller_user)):
        return {"kategorien": alle_kategorien(user), "tags": bekannte_tags(user)}

    @app.get("/api/namen")
    def namen_lesen(user: str = Depends(aktueller_user)):
        return {"namen": archiv.read_names(user)}

    @app.put("/api/namen")
    def namen_schreiben(daten: Namen, user: str = Depends(aktueller_user)):
        with archiv.lock:
            return {"namen": archiv.write_names(user, daten.namen)}

    @app.get("/api/fragen")
    def fragen(user: str = Depends(aktueller_user)):
        erledigt = beantwortet(user)
        return [
            {"id": f.id, "text": f.text, "abschnitt": f.abschnitt, "beantwortet": f.text in erledigt}
            for f in fragen_von(user)
        ]

    @app.get("/api/fragen/heute")
    def heute(ueberspringen: int = 0, user: str = Depends(aktueller_user)):
        alle = fragen_von(user)
        erledigt = beantwortet(user)
        offen = [f for f in alle if f.text not in erledigt]
        f = frage_des_tages(offen, dt.date.today(), ueberspringen)
        return {
            "frage": None if f is None else {"id": f.id, "text": f.text, "abschnitt": f.abschnitt},
            "offen": len(offen),
            "gesamt": len(alle),
        }

    @app.get("/api/katalog")
    def katalog_lesen(user: str = Depends(aktueller_user)):
        return katalog_antwort(user)

    @app.put("/api/katalog")
    def katalog_aendern(daten: Katalog, user: str = Depends(aktueller_user)):
        try:
            neu = fragenkatalog.ordnen([(a.name, [(f.text, f.zuerst) for f in a.fragen]) for a in daten.abschnitte])
        except ValueError as e:
            raise HTTPException(422, str(e))
        with archiv.lock:
            katalog_speichern(user, neu)
        return katalog_antwort(user)

    @app.delete("/api/katalog")
    def katalog_zuruecksetzen(user: str = Depends(aktueller_user)):
        """Wieder der mitgelieferte Katalog. Der eigene landet im Papierkorb."""
        with archiv.lock:
            katalog_in_papierkorb(user)
        return katalog_antwort(user)

    @app.post("/api/katalog/standard")
    def katalog_standard_dazu(user: str = Depends(aktueller_user)):
        """Fehlende mitgelieferte Fragen in den eigenen Katalog aufnehmen."""
        with archiv.lock:
            if eigener_katalog(user).exists():
                standard = fragenkatalog.gliedern(lade_fragen(s.fragen))
                katalog_speichern(user, fragenkatalog.ergaenzen(abschnitte_von(user), standard))
        return katalog_antwort(user)

    @app.get("/api/katalog/export")
    def katalog_export(user: str = Depends(aktueller_user)):
        return Response(
            fragenkatalog.schreiben(abschnitte_von(user)),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="fragenkatalog-{dt.date.today()}.md"'},
        )

    @app.post("/api/katalog/import")
    def katalog_import(daten: KatalogImport, user: str = Depends(aktueller_user)):
        try:
            neu = fragenkatalog.lesen(daten.text)
            if not fragenkatalog.anzahl(neu):
                raise ValueError("In der Datei stehen keine Fragen.")
            with archiv.lock:
                alt = abschnitte_von(user)
                zusammen = fragenkatalog.ergaenzen(alt, neu)
                if daten.modus == "ergaenzen":
                    katalog_speichern(user, zusammen)
                elif daten.modus == "ersetzen":
                    katalog_in_papierkorb(user)
                    katalog_speichern(user, neu)
        except ValueError as e:
            raise HTTPException(422, str(e))
        return {
            "fragen": fragenkatalog.anzahl(neu),
            "abschnitte": len(neu),
            "neu": fragenkatalog.anzahl(zusammen) - fragenkatalog.anzahl(alt),
            "katalog": katalog_antwort(user),
        }

    # --- Geschichten ------------------------------------------------------------

    def finde(gid: str, user: str) -> tuple[Path, StoryFile]:
        row = db.one("SELECT pfad FROM geschichten WHERE id=? AND user=?", gid, user)
        if row is None:
            raise HTTPException(404, "Geschichte nicht gefunden")
        ordner = archiv.root / row["pfad"]
        if not (ordner / GESCHICHTE).exists():
            reindex_all(db, archiv)
            row = db.one("SELECT pfad FROM geschichten WHERE id=? AND user=?", gid, user)
            if row is None:
                raise HTTPException(404, "Geschichte nicht gefunden")
            ordner = archiv.root / row["pfad"]
        return ordner, StoryFile.load(ordner / GESCHICHTE)

    def detail(gid: str, user: str) -> dict:
        ordner, sf = finde(gid, user)
        m = sf.meta
        aufnahmen = []
        for a in sf.aufnahmen:
            if not isinstance(a, dict) or not a.get("datei"):
                continue
            vtt = Path(a["datei"]).stem + ".vtt"
            aufnahmen.append(
                {
                    "datei": a["datei"],
                    "typ": a.get("typ", "audio"),
                    "von": a.get("von"),
                    "aufgenommen": a.get("aufgenommen"),
                    "abschrift": a.get("abschrift", "offen"),
                    "text": sf.erzaehlt(a["datei"]),
                    "url": f"/api/geschichten/{gid}/dateien/{a['datei']}",
                    "vtt": f"/api/geschichten/{gid}/dateien/{vtt}" if (ordner / vtt).exists() else None,
                    # nur bei älteren Antworten auf Nachfragen der KI (bis 0.2.0)
                    "nachfrage": a.get("nachfrage"),
                }
            )
        return {
            "id": gid,
            "titel": m.get("titel"),
            "passiert": m.get("passiert"),
            "orte": namen_liste(m.get("orte")),
            "personen": namen_liste(m.get("personen")),
            "frage": m.get("frage"),
            "gefragt_von": m.get("gefragt_von"),
            "kategorie": m.get("kategorie") or None,
            "tags": tags_aufraeumen(m.get("tags")),
            **familie.freigabe_lesen(db, user)(m.get("freigabe"), freigegeben_fuer(m)),
            "erstellt": m.get("erstellt"),
            "pfad": archiv.rel(ordner),
            "aufnahmen": aufnahmen,
            "fotos": [
                {
                    "datei": f["datei"],
                    "beschreibung": f.get("beschreibung") or "",
                    "aufgenommen": f.get("aufgenommen"),
                    "url": f"/api/geschichten/{gid}/dateien/{f['datei']}",
                    "vorschau": f"/api/geschichten/{gid}/vorschau/{f['datei']}?g=400",
                    "gross": f"/api/geschichten/{gid}/vorschau/{f['datei']}?g=1600",
                }
                for f in fotos_von(sf)
            ],
            "nur_zuhause": nur_zuhause(sf),
            # Der PC arbeitet noch an der Geschichte (Abschrift, Tags, Personen)
            "in_arbeit": db.one(
                "SELECT count(*) n FROM auftraege WHERE geschichte_id=? AND status IN ('offen','laeuft')", gid
            )["n"]
            > 0,
        }

    def upload_uebernehmen(upload_id: str, user: str) -> tuple[Path, str]:
        row = db.one("SELECT * FROM uploads WHERE id=? AND user=?", upload_id, user)
        if row is None:
            raise HTTPException(404, "Upload nicht gefunden")
        if row["offset"] != row["laenge"]:
            raise HTTPException(409, "Upload ist noch nicht vollständig")
        return tus.upload_pfad(s.daten, upload_id), row["mime"] or ""

    @app.get("/api/geschichten")
    def liste(user: str = Depends(aktueller_user)):
        rows = db.all(
            "SELECT id, titel, passiert, frage, kategorie, tags, titelbild, freigabe, freigegeben_fuer, erstellt, n_aufnahmen "
            "FROM geschichten WHERE user=? ORDER BY passiert IS NULL, passiert, erstellt",
            user,
        )
        sichtbar = familie.freigabe_lesen(db, user)
        return [
            {k: r[k] for k in r.keys() if k != "freigegeben_fuer"}
            | sichtbar(r["freigabe"], json.loads(r["freigegeben_fuer"]))
            | {
                "tags": json.loads(r["tags"] or "[]"),
                "titelbild": f"/api/geschichten/{r['id']}/vorschau/{r['titelbild']}?g=400" if r["titelbild"] else None,
            }
            for r in rows
        ]

    @app.post("/api/geschichten", status_code=201)
    def anlegen(daten: NeueGeschichte, user: str = Depends(aktueller_user)):
        if daten.freigabe not in FREIGABEN:
            raise HTTPException(422, "Unbekannte Freigabe")
        # Gibt es die Frage nicht mehr, wird es trotzdem eine Geschichte: keine Aufnahme geht verloren
        gefragt = daten.familienfrage and db.one(
            "SELECT * FROM familienfragen WHERE id=? AND user=?", daten.familienfrage, user
        )
        if gefragt:
            daten.frage = gefragt["text"]
        kategorie = pruefe_kategorie(daten.kategorie, user)
        if kategorie is None and daten.frage:
            # Antwort auf eine Frage: Kategorie ist deren Lebensabschnitt
            kategorie = next((f.abschnitt for f in fragen_von(user) if f.text == daten.frage.strip()), None)
        # Gibt es die Zugänge nicht mehr, bleibt die Geschichte privat
        fuer = familie.freigabe_eintraege(db, user, daten.fuer) if daten.freigabe == "personen" else []
        freigabe = "privat" if daten.freigabe == "personen" and not fuer else daten.freigabe
        if daten.spaeter and freigabe != "privat":
            freigabe = "nach-meinem-tod"
        quelle, mime = upload_uebernehmen(daten.upload_id, user)
        try:
            ordner = archiv.create_story(
                user, daten.titel, daten.passiert, daten.frage, freigabe=freigabe, kategorie=kategorie,
                tags=daten.tags, gefragt_von=gefragt["name"] if gefragt else None, freigegeben_fuer=fuer,
            )
        except ValueError as e:
            raise HTTPException(422, str(e))
        archiv.add_recording(ordner, quelle, mime, user, konto.anzeigename)
        db.run("DELETE FROM uploads WHERE id=?", daten.upload_id)
        gid = index_story(db, archiv, user, ordner)
        if gefragt:
            db.run("UPDATE familienfragen SET status='beantwortet', geschichte_id=? WHERE id=?", gid, gefragt["id"])
        return detail(gid, user)

    @app.get("/api/geschichten/{gid}")
    def zeigen(gid: str, user: str = Depends(aktueller_user)):
        return detail(gid, user)

    @app.patch("/api/geschichten/{gid}")
    def aendern(gid: str, daten: Aenderung, request: Request, user: str = Depends(aktueller_user)):
        felder = daten.model_dump(exclude_unset=True)
        if ist_verwalter(request) and set(felder) - {"freigabe", "fuer"}:
            raise HTTPException(403, "Das kann nur der Erzähler.")
        if "freigabe" in felder and felder["freigabe"] not in FREIGABEN:
            raise HTTPException(422, "Unbekannte Freigabe")
        fuer, spaeter = felder.pop("fuer", []), felder.pop("spaeter", False)
        if felder.get("freigabe") == "personen":
            felder["freigegeben_fuer"] = familie.freigabe_eintraege(db, user, fuer)
            if not felder["freigegeben_fuer"]:
                raise HTTPException(422, "Bitte mindestens eine Person auswählen.")
        if spaeter and felder.get("freigabe") in ("familie", "personen"):
            felder["freigabe"] = "nach-meinem-tod"
        if "kategorie" in felder:
            felder["kategorie"] = pruefe_kategorie(felder["kategorie"], user)
        with archiv.lock:
            ordner, _ = finde(gid, user)
            try:
                neu = archiv.update_meta(ordner, user, **felder)
            except ValueError as e:
                raise HTTPException(422, str(e))
            index_story(db, archiv, user, neu)
        return detail(gid, user)

    @app.post("/api/geschichten/{gid}/aufnahmen", status_code=201)
    def aufnahme_dazu(gid: str, daten: NeueAufnahme, user: str = Depends(aktueller_user)):
        quelle, mime = upload_uebernehmen(daten.upload_id, user)
        with archiv.lock:
            ordner, _ = finde(gid, user)
            archiv.add_recording(ordner, quelle, mime, user, konto.anzeigename)
            db.run("DELETE FROM uploads WHERE id=?", daten.upload_id)
            index_story(db, archiv, user, ordner)
        return detail(gid, user)

    @app.post("/api/geschichten/{gid}/aufnahmen/{datei}/neu-abschreiben")
    def neu_abschreiben(gid: str, datei: str, user: str = Depends(aktueller_user)):
        with archiv.lock:
            ordner, sf = finde(gid, user)
            a = sf.aufnahme(datei)
            if a is None:
                raise HTTPException(404, "Aufnahme nicht gefunden")
            if a.get("abschrift") != "fehler":
                raise HTTPException(409, "Nur fehlgeschlagene Abschriften können neu gestartet werden")
            a["abschrift"] = "offen"
            sf.save(ordner / GESCHICHTE)
            index_story(db, archiv, user, ordner)
        return detail(gid, user)

    @app.put("/api/geschichten/{gid}/aufnahmen/{datei}/abschrift")
    def abschrift_korrigieren(gid: str, datei: str, daten: Abschrift, user: str = Depends(aktueller_user)):
        with archiv.lock:
            ordner, sf = finde(gid, user)
            try:
                archiv.edit_transcript(ordner, datei, daten.text)
            except KeyError:
                raise HTTPException(404, "Aufnahme nicht gefunden")
            except ValueError as e:
                raise HTTPException(409, str(e))
            index_story(db, archiv, user, ordner)
        return detail(gid, user)

    # --- Suche ------------------------------------------------------------------

    # POST, damit die gesuchten Wörter nicht in den Zugriffsprotokollen landen
    @app.post("/api/suche")
    def suchen(daten: Suchanfrage, user: str = Depends(aktueller_user)):
        """Passende Geschichten: id → Ausschnitt um die Fundstelle."""
        gesucht = suche.woerter(daten.text)
        raus = {}
        for r in db.all("SELECT id, suchfelder FROM geschichten WHERE user=?", user):
            if t := suche.treffer(json.loads(r["suchfelder"]), gesucht):
                raus[r["id"]] = t
        return raus

    # --- Archivieren und Löschen --------------------------------------------------

    @app.post("/api/geschichten/{gid}/archivieren")
    def archivieren(gid: str, user: str = Depends(aktueller_user)):
        with archiv.lock:
            ordner, _ = finde(gid, user)
            archiv.archivieren(ordner, user)
            aus_index_entfernen(db, gid)
        return {"ok": True}

    def archivierte(gid: str, user: str) -> StoryFile:
        try:
            return archiv.finde_archivierte(user, gid)[1]
        except KeyError:
            raise HTTPException(404, "Diese Geschichte liegt nicht im Archiv.")

    def frist_vorbei(sf: StoryFile) -> bool:
        ab = frei_ab(sf)
        return ab is not None and ab <= dt.date.today()

    @app.get("/api/archiviert")
    def archiv_liste(user: str = Depends(aktueller_user)):
        return {
            "frist_tage": FRIST_TAGE,
            "geschichten": [
                {
                    "id": str(sf.meta["id"]),
                    "titel": str(sf.meta.get("titel") or "Ohne Titel"),
                    "passiert": sf.meta.get("passiert"),
                    "archiviert": sf.meta.get("archiviert"),
                    "frei_ab": ab.isoformat() if (ab := frei_ab(sf)) else None,
                    "frei": frist_vorbei(sf),
                    "n_aufnahmen": len(sf.aufnahmen),
                    "n_fotos": len(fotos_von(sf)),
                }
                for _, sf in archiv.archivierte(user)
            ],
        }

    @app.post("/api/archiviert/{gid}/wiederherstellen")
    def wiederherstellen(gid: str, user: str = Depends(aktueller_user)):
        with archiv.lock:
            archivierte(gid, user)
            if db.one("SELECT id FROM geschichten WHERE id=?", gid):
                raise HTTPException(409, "Diese Geschichte gibt es schon in der Zeitleiste.")
            index_story(db, archiv, user, archiv.wiederherstellen(user, gid))
        return {"ok": True}

    @app.post("/api/archiviert/{gid}/loeschen")
    def endgueltig_loeschen(gid: str, daten: Loeschen, request: Request, user: str = Depends(aktueller_user)):
        with archiv.lock:
            if not frist_vorbei(archivierte(gid, user)):
                if daten.bestaetigung.strip().lower() != "löschen":
                    raise HTTPException(422, "Zur Bestätigung bitte das Wort löschen eintippen.")
                if gedrosselt(request):
                    raise HTTPException(429, "Zu viele Versuche. Bitte später noch einmal.")
                if not auth.pruefe_passwort(daten.passwort, konto.passwort_hash):
                    fehlversuch(request)
                    raise HTTPException(403, "Das Passwort stimmt nicht.")
            archiv.endgueltig_loeschen(user, gid)
            if not db.one("SELECT id FROM geschichten WHERE id=?", gid):
                fotos.vorschau_entfernen(s.daten / "vorschau", gid)
        log.info("Archivierte Geschichte %s endgültig gelöscht", gid)
        return {"ok": True}

    # --- Fotos ----------------------------------------------------------------

    @app.post("/api/geschichten/{gid}/fotos", status_code=201)
    def foto_dazu(gid: str, daten: NeuesFoto, user: str = Depends(aktueller_user)):
        quelle, mime = upload_uebernehmen(daten.upload_id, user)
        name = (db.one("SELECT dateiname FROM uploads WHERE id=?", daten.upload_id) or {"dateiname": None})["dateiname"]
        if not mime.startswith("image/") and name:
            mime = mimetypes.guess_type(name)[0] or mime
        with archiv.lock:
            ordner, _ = finde(gid, user)
            try:
                archiv.add_photo(ordner, quelle, mime, daten.beschreibung, fotos.exif_datum(quelle), name)
            except ValueError as e:
                raise HTTPException(415, str(e))
            db.run("DELETE FROM uploads WHERE id=?", daten.upload_id)
            index_story(db, archiv, user, ordner)
        return detail(gid, user)

    @app.patch("/api/geschichten/{gid}/fotos/{datei}")
    def foto_aendern(gid: str, datei: str, daten: FotoAenderung, user: str = Depends(aktueller_user)):
        with archiv.lock:
            ordner, _ = finde(gid, user)
            try:
                archiv.update_photo(ordner, datei, daten.beschreibung)
            except KeyError:
                raise HTTPException(404, "Foto nicht gefunden")
            index_story(db, archiv, user, ordner)
        return detail(gid, user)

    @app.delete("/api/geschichten/{gid}/fotos/{datei}")
    def foto_entfernen(gid: str, datei: str, user: str = Depends(aktueller_user)):
        with archiv.lock:
            ordner, _ = finde(gid, user)
            try:
                archiv.remove_photo(ordner, user, datei)
            except KeyError:
                raise HTTPException(404, "Foto nicht gefunden")
            index_story(db, archiv, user, ordner)
        return detail(gid, user)

    @app.get("/api/geschichten/{gid}/vorschau/{datei}")
    def foto_vorschau(gid: str, datei: str, g: int = 400, user: str = Depends(aktueller_user)):
        ordner, sf = finde(gid, user)
        if g not in fotos.GROESSEN or datei not in {f["datei"] for f in fotos_von(sf)}:
            raise HTTPException(404, "Foto nicht gefunden")
        quelle = datei_in(ordner, sf, datei)
        bild = fotos.vorschau(quelle, s.daten / "vorschau" / gid / f"{datei}-{g}.jpg", g)
        return FileResponse(bild, headers={"Cache-Control": "private, max-age=86400"})

    def datei_in(ordner: Path, sf: StoryFile, datei: str) -> Path:
        erlaubt = {f["datei"] for f in fotos_von(sf)}
        for a in sf.aufnahmen:
            if isinstance(a, dict) and a.get("datei"):
                erlaubt.add(a["datei"])
                erlaubt.add(Path(a["datei"]).stem + ".vtt")
        pfad = ordner / datei
        if datei not in erlaubt or "/" in datei or not pfad.is_file():
            raise HTTPException(404, "Datei nicht gefunden")
        return pfad

    @app.get("/api/geschichten/{gid}/dateien/{datei}")
    def datei(gid: str, datei: str, user: str = Depends(aktueller_user)):
        ordner, sf = finde(gid, user)
        pfad = datei_in(ordner, sf, datei)
        art = "text/vtt" if pfad.suffix == ".vtt" else None
        return FileResponse(pfad, media_type=art)

    app.include_router(
        familie.router(s, db, konto, familie.Helfer(aktueller_user, finde, datei_in, gedrosselt, fehlversuch))
    )

    app.include_router(push.router(db, aktueller_user))
    app.include_router(nachlass.router(s, db, konto, aktueller_user, gedrosselt, fehlversuch))

    # --- Abschreib-Dienst -------------------------------------------------------

    def anbieter_merken(kopf: str) -> None:
        """Der Worker sagt bei jeder Abfrage, womit er abschreibt und einordnet (für die Anzeige)."""
        try:
            roh = json.loads(kopf[:2000]) if kopf else {}
        except ValueError:
            return

        def sauber(x) -> dict | None:
            if not isinstance(x, dict):
                return None
            return {k: x[k] for k in ("art", "host", "modell", "geraet", "extern")
                    if isinstance(x.get(k), (str, bool)) and len(str(x[k])) <= 100}

        worker_stand.update(zeit=time.time(), abschrift=sauber(roh.get("abschrift")), ki=sauber(roh.get("ki")))

    @app.get("/api/ki-status")
    def ki_status(user: str = Depends(aktueller_user)):
        return worker_stand

    @app.post("/api/worker/auftrag", dependencies=[Depends(worker)])
    def auftrag_holen(request: Request, arten: str = "abschrift"):
        anbieter_merken(request.headers.get("X-SMB-Anbieter", ""))
        # Ältere Worker kennen nur "abschrift"; wer mehr kann, sagt es mit ?arten=abschrift,tags
        erlaubt = [a for a in arten.split(",") if a in ("abschrift", "tags", "personen")] or ["abschrift"]
        platzhalter = ",".join("?" * len(erlaubt))
        jetzt = time.time()
        with db.conn() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute(
                "UPDATE auftraege SET status='offen' WHERE status='laeuft' AND geholt_am < ?",
                (jetzt - AUFTRAG_TIMEOUT,),
            )
            row = c.execute(
                "SELECT a.id, a.art, a.datei, a.geschichte_id, g.titel, g.frage, g.user FROM auftraege a "
                "JOIN geschichten g ON g.id=a.geschichte_id "
                f"WHERE a.status='offen' AND a.art IN ({platzhalter}) "
                "AND (a.nicht_vor IS NULL OR a.nicht_vor <= ?) "
                "ORDER BY CASE a.art WHEN 'abschrift' THEN 0 WHEN 'tags' THEN 1 ELSE 2 END, "
                "a.erstellt, a.id LIMIT 1",
                (*erlaubt, jetzt),
            ).fetchone()
            if row is None:
                c.execute("COMMIT")
                return Response(status_code=204)
            c.execute(
                "UPDATE auftraege SET status='laeuft', geholt_am=?, versuche=versuche+1 WHERE id=?",
                (jetzt, row["id"]),
            )
            c.execute("COMMIT")
        if row["art"] == "personen":
            ordner, sf = finde(row["geschichte_id"], row["user"])
            texte = [sf.erzaehlt(a["datei"]) for a in sf.aufnahmen if isinstance(a, dict) and a.get("datei")]
            return {
                "id": row["id"],
                "art": "personen",
                "geschichte_id": row["geschichte_id"],
                "nur_zuhause": nur_zuhause(sf),
                # Worker bis 0.2.0 kennen nur dieses Feld
                "nachfragen_modus": "aus" if nur_zuhause(sf) else "auto",
                "titel": row["titel"],
                "frage": row["frage"],
                "erzaehler": konto.anzeigename,
                "text": "\n\n".join(t for t in texte if t)[:12000],
                "personen_bekannt": [
                    e["name"] + (f" ({e['beziehung']})" if e.get("beziehung") else "")
                    + (f" (auch: {', '.join(e['auch'])})" if e["auch"] else "")
                    for e in verzeichnis_liste(row["user"], "personen")[:80]
                ],
                "orte_bekannt": [e["name"] for e in verzeichnis_liste(row["user"], "orte")[:80]],
            }
        if row["art"] == "tags":
            ordner, sf = finde(row["geschichte_id"], row["user"])
            texte = [sf.erzaehlt(a["datei"]) for a in sf.aufnahmen if isinstance(a, dict) and a.get("datei")]
            return {
                "id": row["id"],
                "art": "tags",
                "geschichte_id": row["geschichte_id"],
                "nur_zuhause": nur_zuhause(sf),
                # Worker bis 0.2.0 kennen nur dieses Feld
                "nachfragen_modus": "aus" if nur_zuhause(sf) else "auto",
                "titel": row["titel"],
                "frage": row["frage"],
                "text": "\n\n".join(t for t in texte if t)[:12000],
                "kategorien": alle_kategorien(row["user"]),
                "tags_bekannt": [t for t in bekannte_tags(row["user"]) if t.lower() != TAGEBUCH.lower()][:80],
            }
        # Eigene Namensliste zuerst, dann Personen und Orte mit Namen (Verwandtschaftswörter kennt Whisper)
        namen = archiv.read_names(row["user"])
        for art in ("personen", "orte"):
            namen += [e["name"] for e in verzeichnis_liste(row["user"], art)[:30] if e["name"].lower() not in VERWANDTE]
        hinweis = whisper_hinweis(row["titel"], row["frage"], namen_aufraeumen(namen)[:60])
        return {
            "id": row["id"],
            "art": "abschrift",
            "datei": row["datei"],
            "geschichte_id": row["geschichte_id"],
            "hinweis": hinweis,
            "url": f"/api/worker/auftrag/{row['id']}/datei",
        }

    def auftrag(aid: int):
        row = db.one(
            "SELECT a.*, g.pfad, g.user FROM auftraege a JOIN geschichten g ON g.id=a.geschichte_id WHERE a.id=?",
            aid,
        )
        if row is None:
            raise HTTPException(404, "Auftrag nicht gefunden")
        return row

    @app.get("/api/worker/auftrag/{aid}/datei", dependencies=[Depends(worker)])
    def auftrag_datei(aid: int):
        row = auftrag(aid)
        ordner, sf = finde(row["geschichte_id"], row["user"])
        return FileResponse(datei_in(ordner, sf, row["datei"]))

    @app.post("/api/worker/auftrag/{aid}/ergebnis", dependencies=[Depends(worker)])
    def auftrag_ergebnis(aid: int, daten: Ergebnis):
        row = auftrag(aid)
        with archiv.lock:
            ordner, _ = finde(row["geschichte_id"], row["user"])
            if row["art"] == "tags":
                kategorie = daten.kategorie if daten.kategorie in alle_kategorien(row["user"]) else None
                archiv.set_auto_tags(ordner, kategorie, daten.tags)
            elif row["art"] == "personen":
                archiv.set_auto_verzeichnis(ordner, daten.personen, daten.orte)
            else:
                archiv.set_transcript(ordner, row["datei"], daten.segmente, daten.sprache)
            index_story(db, archiv, row["user"], ordner)
        db.run("UPDATE auftraege SET status='fertig', fehler=NULL WHERE id=?", aid)
        return {"ok": True}

    @app.post("/api/worker/auftrag/{aid}/fehler", dependencies=[Depends(worker)])
    def auftrag_fehler(aid: int, daten: Fehler = Body(default=Fehler())):
        row = auftrag(aid)
        endgueltig = row["versuche"] >= MAX_VERSUCHE
        # Nicht sofort wiederholen: 10 Minuten pro bisherigem Versuch warten
        db.run(
            "UPDATE auftraege SET status=?, fehler=?, nicht_vor=? WHERE id=?",
            "fehler" if endgueltig else "offen",
            daten.fehler[:2000],
            time.time() + WIEDERHOLEN_NACH * row["versuche"],
            aid,
        )
        if endgueltig and row["art"] == "abschrift":
            with archiv.lock:
                ordner, _ = finde(row["geschichte_id"], row["user"])
                archiv.mark_transcript_failed(ordner, row["datei"])
                index_story(db, archiv, row["user"], ordner)
        return {"ok": True, "endgueltig": endgueltig}

    # --- Oberfläche -------------------------------------------------------------

    @app.exception_handler(404)
    async def nicht_gefunden(request: Request, exc):
        detail_text = getattr(exc, "detail", "Nicht gefunden")
        return JSONResponse({"detail": detail_text}, status_code=404, headers=getattr(exc, "headers", None))

    if s.web and s.web.is_dir():
        web = s.web.resolve()

        @app.get("/{pfad:path}", include_in_schema=False)
        def oberflaeche(pfad: str):
            if pfad.startswith("api/"):
                raise HTTPException(404)
            ziel = (web / pfad).resolve()
            if pfad and ziel.is_file() and ziel.is_relative_to(web):
                cache = "public, max-age=31536000, immutable" if pfad.startswith("assets/") else "no-cache"
                return FileResponse(ziel, headers={"Cache-Control": cache})
            return FileResponse(web / "index.html", headers={"Cache-Control": "no-cache"})

    return app
