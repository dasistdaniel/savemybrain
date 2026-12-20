"""Lesezugang für die Familie: Link, PIN, nur Freigegebenes, Fragen."""

import io
import json

import pytest
from conftest import PASSWORT, hochladen
from fastapi.testclient import TestClient
from smb_server.familie import MAX_FALSCHE_PIN, MAX_FRAGEN_AM_TAG
from smb_shared import StoryFile

PIN = "4711"


def _geschichte(c, titel, **mehr):
    return c.post("/api/geschichten", json=dict(upload_id=hochladen(c, b"TON"), titel=titel) | mehr).json()


def _foto(c, gid):
    from PIL import Image

    b = io.BytesIO()
    exif = Image.Exif()
    exif.get_ifd(0x8825)[1] = "N"  # Aufnahmeort
    Image.new("RGB", (800, 600), "red").save(b, "JPEG", exif=exif)
    uid = hochladen(c, b.getvalue(), mime="image/jpeg", stueck=1 << 16)
    return c.post(f"/api/geschichten/{gid}/fotos", json=dict(upload_id=uid, beschreibung="Am Strand")).json()["fotos"][0]


def _zugang(c, name="Lisa", pin=PIN):
    r = c.post("/api/zugaenge", json=dict(name=name, pin=pin))
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
def lisa(angemeldet, client):
    """Ein zweiter Browser, angemeldet über Lisas Link."""
    z = _zugang(angemeldet)
    with_cookies = TestClient(client.app)
    assert with_cookies.post(f"/api/familie/zugang/{z['token']}/anmelden", json=dict(pin=PIN)).status_code == 200
    with_cookies.zugang = z
    return with_cookies


def test_pin_und_link(angemeldet, client):
    z = _zugang(angemeldet, " Lisa ")
    assert z["name"] == "Lisa" and z["pin"] is True
    # Weder PIN noch Hash verlassen den Server
    assert set(z) == {"id", "name", "token", "erstellt", "zuletzt", "pin", "gesperrt"} and "scrypt" not in json.dumps(z)
    for schlecht in ("12", "abcd", "1111", "1234", "8765", "123456789", "٤٧١١"):
        assert angemeldet.post("/api/zugaenge", json=dict(name="X", pin=schlecht)).status_code == 422, schlecht
    gast = TestClient(client.app)
    link = f"/api/familie/zugang/{z['token']}"
    assert gast.get(link).json() == dict(von="Anna", name="Lisa", pin=True, angemeldet=False, fragen=True)
    assert gast.get("/api/familie/zugang/falsch-falsch-falsch-falsch").status_code == 404
    for falsch in (dict(pin="0815"), dict(pin=""), {}):
        assert gast.post(f"{link}/anmelden", json=falsch).status_code == 403
    assert gast.get("/api/familie/geschichten").status_code == 401
    r = gast.post(f"{link}/anmelden", json=dict(pin=f" {PIN} "))
    assert r.status_code == 200 and "httponly" in r.headers["set-cookie"].lower() and "path=/api/familie" in r.headers["set-cookie"].lower()
    assert gast.get(link).json()["angemeldet"] is True and gast.get("/api/familie/geschichten").json() == []
    # Mit Lisas Anmeldung kommt man nicht in den Link eines anderen
    tom = _zugang(angemeldet, "Tom")
    assert gast.get(f"/api/familie/zugang/{tom['token']}").json()["angemeldet"] is False


def test_sperre_nach_falschen_pins_und_neue_pin(angemeldet, client, lisa):
    link = f"/api/familie/zugang/{lisa.zugang['token']}"
    gast = TestClient(client.app)
    for _ in range(MAX_FALSCHE_PIN):
        assert gast.post(f"{link}/anmelden", json=dict(pin="0815")).status_code == 403
    # Jetzt hilft auch die richtige nicht mehr, der Erzähler selbst ist davon nicht betroffen
    assert gast.post(f"{link}/anmelden", json=dict(pin=PIN)).status_code == 423
    assert angemeldet.get("/api/zugaenge").json()[0]["gesperrt"] is True
    assert TestClient(client.app).post("/api/anmelden", json=dict(passwort=PASSWORT)).status_code == 200
    zid = lisa.zugang["id"]
    assert angemeldet.post(f"/api/zugaenge/{zid}/pin", json=dict(pin="2580")).json()["gesperrt"] is False
    assert lisa.get("/api/familie/geschichten").status_code == 401  # alte Geräte sind abgemeldet
    assert gast.post(f"{link}/anmelden", json=dict(pin=PIN)).status_code == 403
    assert gast.post(f"{link}/anmelden", json=dict(pin="2580")).status_code == 200
    # Entfernen wirkt sofort
    assert angemeldet.delete(f"/api/zugaenge/{zid}").status_code == 200
    assert gast.get("/api/familie/geschichten").status_code == 401 and gast.get(link).status_code == 410
    assert angemeldet.get("/api/zugaenge").json() == []


def test_ohne_pin(angemeldet, client):
    c = angemeldet
    z = c.post("/api/zugaenge", json=dict(name="Oma", pin=" ")).json()
    assert z["pin"] is False
    _geschichte(c, "Sommer", freigabe="familie"), _geschichte(c, "Geheimnis")
    oma, link = TestClient(client.app), f"/api/familie/zugang/{z['token']}"
    assert oma.get(link).json()["pin"] is False
    # Auch ohne PIN zählt der Link: erst mit ihm gibt es eine Sitzung
    assert oma.get("/api/familie/geschichten").status_code == 401
    assert oma.post(f"{link}/anmelden", json={}).status_code == 200
    assert [g["titel"] for g in oma.get("/api/familie/geschichten").json()] == ["Sommer"]
    # PIN nachträglich: ab sofort nötig, auch auf schon benutzten Geräten. Und wieder weg
    assert c.post(f"/api/zugaenge/{z['id']}/pin", json=dict(pin=PIN)).json()["pin"] is True
    assert oma.get("/api/familie/geschichten").status_code == 401
    assert oma.post(f"{link}/anmelden", json={}).status_code == 403
    assert oma.post(f"{link}/anmelden", json=dict(pin=PIN)).status_code == 200
    assert c.post(f"/api/zugaenge/{z['id']}/pin", json=dict(pin="")).json()["pin"] is False
    assert TestClient(client.app).post(f"{link}/anmelden", json={}).status_code == 200


def test_nur_freigegebenes_ist_sichtbar(angemeldet, lisa):
    c = angemeldet
    frei, geheim = _geschichte(c, "Sommer", freigabe="familie"), _geschichte(c, "Geheimnis")
    spaeter = _geschichte(c, "Testament", freigabe="familie", spaeter=True)
    fotos = [_foto(c, g["id"]) for g in (frei, geheim, spaeter)]
    assert [g["titel"] for g in lisa.get("/api/familie/geschichten").json()] == ["Sommer"]
    for g, foto in zip((geheim, spaeter), fotos[1:]):
        basis = f"/api/familie/geschichten/{g['id']}"
        for p in ("", f"/dateien/{g['aufnahmen'][0]['datei']}", f"/vorschau/{foto['datei']}"):
            assert lisa.get(basis + p).status_code == 404, p
    assert lisa.post("/api/familie/suche", json=dict(text="geheimnis")).json() == {}
    assert list(lisa.post("/api/familie/suche", json=dict(text="sommer")).json()) == [frei["id"]]

    g = lisa.get(f"/api/familie/geschichten/{frei['id']}").json()
    assert g["aufnahmen"][0]["von"] == "Anna" and lisa.get(g["aufnahmen"][0]["url"]).content == b"TON"
    from PIL import Image

    klein = lisa.get(g["fotos"][0]["vorschau"])
    assert klein.headers["content-type"] == "image/jpeg" and not dict(Image.open(io.BytesIO(klein.content)).getexif())
    assert dict(Image.open(io.BytesIO(c.get(fotos[0]["url"]).content)).getexif())  # im Original steht es noch
    # Interna und das Originalfoto (evtl. mit Aufnahmeort) bleiben draußen
    assert not {"pfad", "freigabe", "nur_zuhause"} & set(g) and "url" not in g["fotos"][0]
    assert lisa.get(f"/api/familie/geschichten/{frei['id']}/dateien/{fotos[0]['datei']}").status_code == 404

    # Freigabe zurücknehmen oder archivieren wirkt sofort
    ton = g["aufnahmen"][0]["url"]
    c.patch(f"/api/geschichten/{frei['id']}", json=dict(freigabe="privat"))
    assert lisa.get(ton).status_code == 404 and lisa.get("/api/familie/geschichten").json() == []
    c.patch(f"/api/geschichten/{frei['id']}", json=dict(freigabe="familie"))
    assert lisa.get(ton).status_code == 200
    c.post(f"/api/geschichten/{frei['id']}/archivieren")
    assert lisa.get(ton).status_code == 404


def _angemeldet(c, client, name):
    z = _zugang(c, name)
    b = TestClient(client.app)
    assert b.post(f"/api/familie/zugang/{z['token']}/anmelden", json=dict(pin=PIN)).status_code == 200
    b.zugang = z
    return b


def test_freigabe_fuer_einzelne(angemeldet, client, lisa, settings):
    c, tom = angemeldet, _angemeldet(angemeldet, client, "Tom")
    alle = _geschichte(c, "Sommer", freigabe="familie")
    nur = _geschichte(c, "Geheimnis", freigabe="personen", fuer=[lisa.zugang["id"]])
    foto = _foto(c, nur["id"])
    assert (nur["freigabe"], nur["fuer"]) == ("personen", [dict(id=lisa.zugang["id"], name="Lisa")])

    def sieht(b):
        return sorted(g["titel"] for g in b.get("/api/familie/geschichten").json())

    def adressen(b):
        basis = f"/api/familie/geschichten/{nur['id']}"
        return {b.get(basis + p).status_code for p in ("", f"/dateien/{nur['aufnahmen'][0]['datei']}", f"/vorschau/{foto['datei']}")}

    assert (sieht(lisa), sieht(tom)) == (["Geheimnis", "Sommer"], ["Sommer"])
    assert (adressen(lisa), adressen(tom)) == ({200}, {404})
    gesucht = dict(text="geheimnis")
    assert list(lisa.post("/api/familie/suche", json=gesucht).json()) == [nur["id"]]
    assert tom.post("/api/familie/suche", json=gesucht).json() == {}
    # Für wen freigegeben ist, erfährt die Familie nicht
    assert not {"freigabe", "fuer"} & set(lisa.get(f"/api/familie/geschichten/{nur['id']}").json())
    # In der Datei stehen Name und Kennung, aber nichts, womit man sich anmelden könnte
    datei = settings.archiv / nur["pfad"] / "geschichte.md"
    assert StoryFile.load(datei).meta["freigegeben_fuer"][0]["name"] == "Lisa" and lisa.zugang["token"] not in datei.read_text()

    # Wechseln wirkt sofort, auch in der Liste des Erzählers
    c.patch(f"/api/geschichten/{nur['id']}", json=dict(freigabe="personen", fuer=[tom.zugang["id"]]))
    assert (adressen(lisa), adressen(tom)) == ({404}, {200})
    stand = {g["titel"]: (g["freigabe"], [z["name"] for z in g["fuer"]]) for g in c.get("/api/geschichten").json()}
    assert stand == {"Sommer": ("familie", []), "Geheimnis": ("personen", ["Tom"])}
    # Andere Angaben ändern lässt die Auswahl stehen
    assert c.patch(f"/api/geschichten/{nur['id']}", json=dict(tags=["x"])).json()["fuer"][0]["name"] == "Tom"
    for falsch in ([], [999]):
        assert c.patch(f"/api/geschichten/{nur['id']}", json=dict(freigabe="personen", fuer=falsch)).status_code == 422
    assert adressen(tom) == {200}
    c.patch(f"/api/geschichten/{nur['id']}", json=dict(freigabe="privat"))
    assert adressen(tom) == {404} and "freigegeben_fuer" not in datei.read_text()
    assert sieht(lisa) == sieht(tom) == [alle["titel"]]


def test_entfernter_zugang_vererbt_nichts(angemeldet, client, lisa):
    c = angemeldet
    g = _geschichte(c, "Geheimnis", freigabe="personen", fuer=[lisa.zugang["id"]])
    c.delete(f"/api/zugaenge/{lisa.zugang['id']}")
    assert c.get(f"/api/geschichten/{g['id']}").json()["freigabe"] == "privat"
    neue_lisa = _angemeldet(c, client, "Lisa")
    assert neue_lisa.get("/api/familie/geschichten").json() == []
    assert neue_lisa.get(f"/api/familie/geschichten/{g['id']}").status_code == 404
    # Aufnahme, die noch auf dem Gerät lag, als der Zugang entfernt wurde: gespeichert, aber privat
    g = _geschichte(c, "Später", freigabe="personen", fuer=[lisa.zugang["id"]])
    assert (g["freigabe"], g["fuer"]) == ("privat", [])


def test_antwort_nur_fuer_die_fragende(angemeldet, client, lisa):
    c, tom = angemeldet, _angemeldet(angemeldet, client, "Tom")
    for b in (lisa, tom):
        b.post("/api/familie/fragen", json=dict(text="Wer war deine erste Liebe?"))
    for f in c.get("/api/familienfragen").json()["offen"]:
        _geschichte(c, "Antwort", familienfrage=f["id"], freigabe="personen", fuer=[lisa.zugang["id"]])
    assert lisa.get("/api/familie/fragen").json()[0]["geschichte_id"]
    assert tom.get("/api/familie/fragen").json()[0]["geschichte_id"] is None


def test_nicht_verkleinerbare_fotos_bleiben_draussen(angemeldet, lisa):
    c = angemeldet
    g = _geschichte(c, "Sommer", freigabe="familie")
    for mime in ("image/heic", "image/jpeg"):
        uid = hochladen(c, b"kein lesbares Bild mit Ort", mime=mime)
        assert c.post(f"/api/geschichten/{g['id']}/fotos", json=dict(upload_id=uid)).status_code == 201
    dateien = [f["datei"] for f in c.get(f"/api/geschichten/{g['id']}").json()["fotos"]]
    assert [f["datei"] for f in lisa.get(f"/api/familie/geschichten/{g['id']}").json()["fotos"]] == dateien[1:]
    for d in dateien:
        assert lisa.get(f"/api/familie/geschichten/{g['id']}/vorschau/{d}").status_code == 404


def test_familie_kommt_nirgends_sonst_hin(angemeldet, client, lisa):
    """Jede Adresse außerhalb von /api/familie/ lehnt Lisas Anmeldung ab, auch mit falschem Cookie-Namen."""
    g = _geschichte(angemeldet, "Sommer", freigabe="familie")
    sitzung = lisa.cookies.get("smb_familie")
    assert sitzung
    offen = {"/api/anmelden", "/api/abmelden", "/api/einrichtung", "/api/nachlass/code"}
    geprueft = 0
    for methode, pfade in client.get("/openapi.json").json()["paths"].items():
        pfad = methode
        if not pfad.startswith("/api/") or pfad in offen or pfad.startswith(("/api/familie/", "/api/einladung/")):
            continue
        echt = pfad.replace("{gid}", g["id"]).replace("{art}", "personen")
        for teil in ("{datei}", "{eid}", "{aid}", "{zid}", "{fid}", "{upload_id}"):
            echt = echt.replace(teil, "1")
        for m in set(pfade) - {"options"}:  # nur die Auskunft, welche tus-Version der Server spricht
            r = client.__class__(client.app).request(m.upper(), echt, headers=dict(Cookie=f"smb_familie={sitzung}; smb_sitzung={sitzung}"), json={})
            assert r.status_code == 401, (m, pfad, r.status_code)
            geprueft += 1
    assert geprueft > 40
    # Und umgekehrt: ohne Familien-Anmeldung geht unter /api/familie/ nichts, auch nicht als Erzähler
    for p in ("geschichten", f"geschichten/{g['id']}", "fragen"):
        assert angemeldet.get("/api/familie/" + p).status_code == 401
    assert angemeldet.post("/api/familie/fragen", json=dict(text="Hallo?")).status_code == 401


def test_fragen_stellen_und_beantworten(angemeldet, client, lisa, settings):
    c = angemeldet
    assert c.get("/api/familienfragen").json() == dict(offen=[], weggelegt=[])
    assert lisa.post("/api/familie/fragen", json=dict(text="  ")).status_code == 422
    lisa.post("/api/familie/fragen", json=dict(text=" Wie war  Oma als Kind? "))
    lisa.post("/api/familie/fragen", json=dict(text="Warst du frech?"))
    lisa.post("/api/familie/fragen", json=dict(text="Wen hast du zuerst geküsst?"))
    oma, frech, kuss = c.get("/api/familienfragen").json()["offen"]
    assert (oma["name"], oma["text"], oma["zugang_id"]) == ("Lisa", "Wie war Oma als Kind?", lisa.zugang["id"])

    g = _geschichte(c, "Oma Gerda", frage="egal", familienfrage=oma["id"], freigabe="familie")
    assert (g["frage"], g["gefragt_von"], g["freigabe"]) == ("Wie war Oma als Kind?", "Lisa", "familie")
    assert StoryFile.load(settings.archiv / g["pfad"] / "geschichte.md").meta["gefragt_von"] == "Lisa"
    _geschichte(c, "Lausbub", familienfrage=frech["id"])  # beantwortet, aber privat
    stand = c.post(f"/api/familienfragen/{kuss['id']}/weglegen").json()
    assert stand["offen"] == [] and [f["id"] for f in stand["weggelegt"]] == [kuss["id"]]

    # Lisa sieht nur die freigegebene Antwort. Weggelegt und privat beantwortet sehen gleich aus
    fragen = {f["text"]: f["geschichte_id"] for f in lisa.get("/api/familie/fragen").json()}
    assert fragen == {"Wie war Oma als Kind?": g["id"], "Warst du frech?": None, "Wen hast du zuerst geküsst?": None}
    assert lisa.get(f"/api/familie/geschichten/{g['id']}").json()["gefragt_von"] == "Lisa"
    assert [f["id"] for f in c.post(f"/api/familienfragen/{kuss['id']}/vorlegen").json()["offen"]] == [kuss["id"]]
    assert c.post(f"/api/familienfragen/{oma['id']}/weglegen").status_code == 404  # schon beantwortet

    # Tom sieht Lisas Fragen nicht
    tom = _zugang(c, "Tom", "2580")
    anderer = TestClient(client.app)
    anderer.post(f"/api/familie/zugang/{tom['token']}/anmelden", json=dict(pin="2580"))
    assert anderer.get("/api/familie/fragen").json() == []
    # Unbekannte Frage: die Aufnahme wird trotzdem gespeichert
    assert _geschichte(c, "Ohne", familienfrage=999)["gefragt_von"] is None


def test_grenze_fuer_fragen(angemeldet, lisa):
    for i in range(MAX_FRAGEN_AM_TAG):
        assert lisa.post("/api/familie/fragen", json=dict(text=f"Frage {i}?")).status_code == 201
    assert lisa.post("/api/familie/fragen", json=dict(text="Noch eine?")).status_code == 429
