"""Benachrichtigungen und Nachlass: Brief, Wartezeit, Stoppen, Verwalter, Freigabe nach dem Tod."""

import io
import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from conftest import PASSWORT, hochladen
from fastapi.testclient import TestClient
from smb_server import nachlass, push
from smb_server.db import DB
from smb_server.woerter import WOERTER
from smb_shared import StoryFile


@pytest.fixture
def post(monkeypatch):
    """Was verschickt würde, ohne Netz und ohne Hintergrund-Thread."""
    raus = []
    monkeypatch.setattr(push, "_schicken", lambda adresse, titel, text, wichtig: not raus.append((adresse, titel, text, wichtig)))
    monkeypatch.setattr(push, "im_hintergrund", lambda f, *a: f(*a))
    return raus


def _geschichte(c, titel, **mehr):
    r = c.post("/api/geschichten", json=dict(upload_id=hochladen(c, b"TON"), titel=titel) | mehr)
    assert r.status_code == 201, r.text
    return r.json()


def _brief(c):
    r = c.post("/api/nachlass/brief", json=dict(passwort=PASSWORT))
    assert r.status_code == 201, r.text
    return " ".join(r.json()["woerter"])


def _familie(c, client, name):
    z = c.post("/api/zugaenge", json=dict(name=name)).json()
    b = TestClient(client.app)
    b.post(f"/api/familie/zugang/{z['token']}/anmelden", json={})
    b.zugang = z
    return b


def _tage_vergehen(settings, tage):
    DB(settings.daten / "index.sqlite").run(
        "UPDATE nachlass SET ausgeloest=ausgeloest-?, gemeldet=gemeldet-?", tage * 86400, tage * 86400
    )


def _sieht(b):
    return sorted(g["titel"] for g in b.get("/api/familie/geschichten").json())


def test_wortliste():
    assert len(WOERTER) == len(set(WOERTER)) == 256
    assert len({w[:4].lower() for w in WOERTER}) == 256 and all(w.isascii() and w.isalpha() for w in WOERTER)
    richtig = WOERTER[:12]
    for text in (" ".join(richtig), "-".join(richtig).upper(), "\n".join(f"{i}. {w}" for i, w in enumerate(richtig, 1)), " ".join(w[:4] for w in richtig)):
        assert nachlass.code_lesen(text) == richtig


def test_brief_und_code(angemeldet, client, settings, post):
    c, fremd = angemeldet, TestClient(client.app)
    assert c.get("/api/nachlass").json()["brief"] is None
    assert c.post("/api/nachlass/brief", json=dict(passwort="falsch")).status_code == 403
    alt, neu = _brief(c), _brief(c)
    # Auf dem Server steht der Code nicht im Klartext
    assert not any(neu.split()[0] in json.dumps(dict(z), default=str) for z in DB(settings.daten / "index.sqlite").all("SELECT * FROM nachlass"))
    assert fremd.post("/api/nachlass/code", json=dict(woerter="Tanne")).status_code == 422
    assert "Wort 12" in fremd.post("/api/nachlass/code", json=dict(woerter=" ".join(neu.split()[:11]) + " Qqqq")).json()["detail"]
    assert fremd.post("/api/nachlass/code", json=dict(woerter=alt)).status_code == 403  # der alte Brief gilt nicht mehr
    assert c.get("/api/ich").json()["nachlass"] is None
    r = fremd.post("/api/nachlass/code", json=dict(woerter=neu.lower()))
    assert r.json()["frei"] is False and "set-cookie" not in r.headers
    assert c.get("/api/ich").json()["nachlass"]["frei"] is False
    # Raten wird gebremst
    for _ in range(10):
        fremd.post("/api/nachlass/code", json=dict(woerter=alt))
    assert fremd.post("/api/nachlass/code", json=dict(woerter=neu)).status_code == 429


def test_wartezeit_und_verwalter(angemeldet, client, settings, post):
    c, lisa, tom = angemeldet, _familie(angemeldet, client, "Lisa"), _familie(angemeldet, client, "Tom")
    offen = _geschichte(c, "Sommer", freigabe="familie")
    alle = _geschichte(c, "Abschied", freigabe="familie", spaeter=True)
    nur = _geschichte(c, "Brief an Lisa", freigabe="personen", fuer=[lisa.zugang["id"]], spaeter=True)
    privat = _geschichte(c, "Geheimnis")
    weg = _geschichte(c, "Peinlich")
    c.post(f"/api/geschichten/{weg['id']}/archivieren")
    assert (alle["freigabe"], alle["spaeter"]) == ("familie", True) and (nur["freigabe"], nur["spaeter"]) == ("personen", True)
    assert StoryFile.load(settings.archiv / nur["pfad"] / "geschichte.md").meta["freigabe"] == "nach-meinem-tod"
    code, erbe = _brief(c), TestClient(client.app)

    def eingeben():
        return erbe.post("/api/nachlass/code", json=dict(woerter=code)).json()["frei"]

    assert eingeben() is False
    for tage in (0, 29.9):
        _tage_vergehen(settings, tage)
        assert eingeben() is False and erbe.get("/api/geschichten").status_code == 401
        assert _sieht(lisa) == _sieht(tom) == ["Sommer"]
        assert lisa.get(f"/api/familie/geschichten/{alle['id']}").status_code == 404
    _tage_vergehen(settings, 0.2)
    # Die Wartezeit ist um: Freigaben gelten sofort, für den Rest muss der Code noch einmal her
    assert _sieht(lisa) == ["Abschied", "Brief an Lisa", "Sommer"] and _sieht(tom) == ["Abschied", "Sommer"]
    assert tom.get(f"/api/familie/geschichten/{nur['id']}").status_code == 404
    assert list(tom.post("/api/familie/suche", json=dict(text="abschied")).json()) == [alle["id"]]
    assert tom.get(f"/api/familie/zugang/{tom.zugang['token']}").json()["fragen"] is False
    assert tom.post("/api/familie/fragen", json=dict(text="Wie geht es dir?")).status_code == 410
    assert erbe.get("/api/geschichten").status_code == 401
    assert eingeben() is True
    assert erbe.get("/api/ich").json()["verwalter"] is True
    assert {g["titel"] for g in erbe.get("/api/geschichten").json()} == {"Sommer", "Abschied", "Brief an Lisa", "Geheimnis"}
    assert erbe.get(privat["aufnahmen"][0]["url"]).content == b"TON"

    # Freigeben und neue Zugänge ja, alles andere nein
    assert erbe.patch(f"/api/geschichten/{privat['id']}", json=dict(freigabe="familie")).status_code == 200
    assert "Geheimnis" in _sieht(tom) and erbe.post("/api/zugaenge", json=dict(name="Oma")).status_code == 201
    assert erbe.patch(f"/api/geschichten/{privat['id']}", json=dict(titel="Anders")).status_code == 403
    assert c.get(f"/api/geschichten/{privat['id']}").json()["titel"] == "Geheimnis"

    z = zipfile.ZipFile(io.BytesIO(erbe.get("/api/herunterladen").content))
    assert z.testzip() is None and len([n for n in z.namelist() if n.endswith("/geschichte.md")]) == 4
    assert not any("archiviert" in n or "papierkorb" in n for n in z.namelist())

    # Der Erzähler lebt doch: alles zurück
    assert c.get("/api/ich").json()["nachlass"]["frei"] is True and c.get("/api/ich").json()["verwalter"] is False
    c.post("/api/nachlass/stoppen")
    assert erbe.get("/api/geschichten").status_code == 401 and _sieht(tom) == ["Geheimnis", "Sommer"]
    assert c.get("/api/ich").json()["nachlass"] is None and offen["id"]


def test_verwalter_darf_nur_was_auf_der_liste_steht(angemeldet, client, settings, post):
    g = _geschichte(angemeldet, "Sommer")
    code, erbe = _brief(angemeldet), TestClient(client.app)
    erbe.post("/api/nachlass/code", json=dict(woerter=code))
    _tage_vergehen(settings, 31)
    erbe.post("/api/nachlass/code", json=dict(woerter=code))
    keks = dict(Cookie=f"smb_nachlass={erbe.cookies.get('smb_nachlass')}")
    offen = ("/api/anmelden", "/api/abmelden", "/api/einrichtung", "/api/nachlass/code", "/api/familie/", "/api/einladung/", "/api/worker/")
    erlaubt = verboten = 0
    for pfad, methoden in client.get("/openapi.json").json()["paths"].items():
        if not pfad.startswith("/api/") or pfad.startswith(offen):
            continue
        echt = pfad.replace("{gid}", g["id"]).replace("{art}", "personen")
        for teil in ("{datei}", "{eid}", "{aid}", "{zid}", "{fid}", "{pid}", "{upload_id}"):
            echt = echt.replace(teil, "999")
        for m in set(methoden) - {"options"}:
            status = TestClient(client.app).request(m.upper(), echt, headers=keks, json={}).status_code
            if (m.upper(), pfad) in nachlass.VERWALTER_DARF:
                erlaubt += 1
                assert status not in (401, 403), (m, pfad, status)
            else:
                verboten += 1
                assert status == 403, (m, pfad, status)
    assert erlaubt == len(nachlass.VERWALTER_DARF) and verboten > 30


def test_entfernte_person_oeffnet_nicht_fuer_alle(angemeldet, client, settings, post):
    """Nach meinem Tod nur für Lisa: ohne Lisas Zugang sieht es niemand, auch bei unlesbarer Angabe in der Datei."""
    c, lisa, tom = angemeldet, _familie(angemeldet, client, "Lisa"), _familie(angemeldet, client, "Tom")
    a, b = (_geschichte(c, t, freigabe="personen", fuer=[lisa.zugang["id"]], spaeter=True) for t in ("Eins", "Zwei"))
    datei = settings.archiv / b["pfad"] / "geschichte.md"
    sf = StoryFile.load(datei)
    sf.meta["freigegeben_fuer"] = "Lisa"
    sf.save(datei)
    c.patch(f"/api/geschichten/{b['id']}", json=dict(tags=["x"]))
    c.delete(f"/api/zugaenge/{lisa.zugang['id']}")
    code = _brief(c)
    c.post("/api/nachlass/code", json=dict(woerter=code))
    _tage_vergehen(settings, 31)
    assert _sieht(tom) == [] and tom.get(f"/api/familie/geschichten/{a['id']}").status_code == 404
    assert tom.get(f"/api/familie/geschichten/{b['id']}").status_code == 404


def test_benachrichtigungen(angemeldet, client, settings, post):
    c, lisa, db = angemeldet, _familie(angemeldet, client, "Lisa"), DB(settings.daten / "index.sqlite")
    a = c.post("/api/push", json=dict(thema="mein-thema", token="tk_geheim")).json()
    assert a["adresse"] == "ntfy.sh/mein-thema" and a["dienst"] == "ntfy" and "geheim" not in json.dumps(a)
    b = c.post("/api/push", json=dict(adresse="gotify://push.example.org/AbCdEfGhIjKlMnO", alles=False)).json()
    assert b["dienst"] == "Gotify" and "AbCdEfGhIjKlMnO" not in json.dumps(b)
    for falsch in (dict(thema=""), dict(thema="a b"), dict(server="ftp://x", thema="a"), dict(adresse="quatsch://x"), dict(adresse="https://ntfy.sh/")):
        assert c.post("/api/push", json=falsch).status_code == 422, falsch
    lisa.post("/api/familie/fragen", json=dict(text="Warst du frech?"))
    # nur an das Ziel für alles, und ohne den Inhalt der Frage
    assert [(x[0].split(":")[0], x[3]) for x in post] == [("ntfys", False)] and "frech" not in post[0][2] and "Lisa" in post[0][2]
    post.clear()
    c.post("/api/nachlass/code", json=dict(woerter=_brief(c)))
    assert [(x[0].split(":")[0], x[3]) for x in post] == [("ntfys", True), ("gotify", True)]
    for tage, erwartet in ((4, 0), (2, 2), (25, 2), (5, 0)):  # nicht zu oft, erinnern, Ende melden, dann Ruhe
        post.clear()
        _tage_vergehen(settings, tage)
        nachlass.alle_benachrichtigen(db)
        assert len(post) == erwartet, tage
    c.delete(f"/api/push/{a['id']}")
    assert [z["id"] for z in c.get("/api/push").json()] == [b["id"]]


def test_unerreichbares_ziel_wird_erneut_versucht(angemeldet, settings, monkeypatch):
    c, db, versuche = angemeldet, DB(settings.daten / "index.sqlite"), []
    monkeypatch.setattr(push, "im_hintergrund", lambda f, *a: f(*a))
    monkeypatch.setattr(push, "_schicken", lambda *a: bool(versuche.append(a)))
    c.post("/api/push", json=dict(thema="weg"))
    c.post("/api/nachlass/code", json=dict(woerter=_brief(c)))
    nachlass.alle_benachrichtigen(db)
    assert len(versuche) == 2 and c.get("/api/push").json()[0]["fehler"] is True


def test_ntfy_bekommt_die_nachricht_wirklich(angemeldet):
    """Einmal ohne Attrappe, gegen einen kleinen Server auf diesem Rechner."""
    da = []

    class Ntfy(BaseHTTPRequestHandler):
        def do_POST(self):
            da.append((self.path, dict(self.headers), self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Ntfy)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        z = angemeldet.post("/api/push", json=dict(server=f"http://127.0.0.1:{srv.server_port}", thema="test", token="tk_abc")).json()
        assert angemeldet.post(f"/api/push/{z['id']}/testen").json()["fehler"] is False
        push._schicken(f"ntfy://127.0.0.1:{srv.server_port}/test", "Alarm", "Text", True)
    finally:
        srv.shutdown()
    pfad, kopf, inhalt = da[0]
    assert "test" in pfad + inhalt.decode() and "Benachrichtigungen kommen an" in inhalt.decode()
    assert kopf["Authorization"] == "Bearer tk_abc"
    assert "X-Priority" not in kopf and da[1][1]["X-Priority"] == "high"
