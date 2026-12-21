"""Ersteinrichtung im Browser, Profil und Passwort."""


import json

import pytest
from fastapi.testclient import TestClient

from smb_server.app import create_app
from smb_server.config import Settings


@pytest.fixture
def frisch(tmp_path):
    fragen = tmp_path / "fragen"
    fragen.mkdir()
    (fragen / "01-kindheit.md").write_text("# Kindheit\n\n- Was ist deine früheste Erinnerung?\n")
    s = Settings(archiv=tmp_path / "archiv", daten=tmp_path / "daten", fragen=fragen, web=None,
                 user="", anzeigename="", passwort_hash="", worker_token="t", cookie_secure=False,
                 rescan_sekunden=3600)
    with TestClient(create_app(s)) as c:
        yield c, s


def code_von(s):
    return (s.daten / "einrichtungscode").read_text().strip()


def test_einrichtung_mit_code(frisch):
    c, s = frisch
    assert c.get("/api/einrichtung").json() == {"noetig": True}
    assert c.post("/api/anmelden", json={"passwort": "irgendwas"}).status_code == 409
    daten = {"code": "FALSCH12", "name": "Anna Müller", "passwort": "sehrgeheim"}
    assert c.post("/api/einrichtung", json=daten).status_code == 403
    r = c.post("/api/einrichtung", json={**daten, "code": code_von(s).lower()})
    assert r.status_code == 200 and r.json() == {"user": "anna-mueller", "anzeigename": "Anna Müller"}
    # gleich angemeldet, Code ist weg, zweite Einrichtung geht nicht
    assert c.get("/api/ich").json()["anzeigename"] == "Anna Müller"
    assert not (s.daten / "einrichtungscode").exists()
    assert c.post("/api/einrichtung", json={**daten, "code": "X"}).status_code == 409
    gespeichert = json.loads((s.daten / "konto.json").read_text())
    assert gespeichert["user"] == "anna-mueller" and "sehrgeheim" not in json.dumps(gespeichert)
    assert (s.daten / "konto.json").stat().st_mode & 0o077 == 0


def test_profil_und_passwort(frisch):
    c, s = frisch
    c.post("/api/einrichtung", json={"code": code_von(s), "name": "Anna", "passwort": "sehrgeheim"})
    p = c.put("/api/profil", json={"anzeigename": "Oma Anna"}).json()
    assert (p["anzeigename"], p["aus_env"]) == ("Oma Anna", False)
    assert c.post("/api/passwort", json={"alt": "falsch!!", "neu": "nochgeheimer"}).status_code == 403
    assert c.post("/api/passwort", json={"alt": "sehrgeheim", "neu": "nochgeheimer"}).status_code == 200
    c.post("/api/abmelden")
    assert c.post("/api/anmelden", json={"passwort": "sehrgeheim"}).status_code == 401
    assert c.post("/api/anmelden", json={"passwort": "nochgeheimer"}).status_code == 200


def test_env_konto_bleibt_wie_es_ist(angemeldet, settings):
    # Bestehende Installation: Name und Passwort kommen aus der .env
    assert angemeldet.get("/api/einrichtung").json() == {"noetig": False}
    p = angemeldet.put("/api/profil", json={"anzeigename": "Anders"}).json()
    assert p["aus_env"] is True and p["anzeigename"] == "Anna"
    assert angemeldet.post("/api/passwort", json={"alt": "geheim", "neu": "nochgeheimer"}).status_code == 409
    roh = json.loads((settings.daten / "konto.json").read_text())
    assert "passwort_hash" not in roh


@pytest.mark.parametrize("wert,http,https", [(None, False, True), ("", False, True), ("auto", False, True), ("0", False, False), ("1", True, True)])
def test_cookie_nur_ueber_https(settings, monkeypatch, wert, http, https):
    """Ohne Einstellung richtet sich das Cookie nach dem Aufruf, 0 und 1 legen es fest."""
    monkeypatch.setenv("SMB_WORKER_TOKEN", "t")
    monkeypatch.delenv("SMB_COOKIE_SECURE", raising=False)
    if wert is not None:
        monkeypatch.setenv("SMB_COOKIE_SECURE", wert)
    settings.cookie_secure = Settings.from_env().cookie_secure
    app = create_app(settings)
    for schema, erwartet in (("http", http), ("https", https)):
        with TestClient(app, base_url=f"{schema}://test") as c:
            r = c.post("/api/anmelden", json={"passwort": "geheim"})
            assert ("Secure" in r.headers["set-cookie"]) is erwartet
