"""Suche über alle Geschichten, Archivieren und endgültiges Löschen."""

import datetime as dt

import pytest
from conftest import PASSWORT, hochladen
from smb_shared import StoryFile
from smb_shared.archive import FRIST_TAGE

SEG = [{"start": 0.0, "end": 2.0, "text": "In Münster auf der Straße stand Onkel Heinz mit dem Moped."}]


def _geschichte(c, titel="Holland", **mehr):
    return c.post("/api/geschichten", json=dict(upload_id=hochladen(c, b"TON"), titel=titel) | mehr).json()


def _abschreiben(client, kopf, segmente=SEG):
    a = client.post("/api/worker/auftrag", headers=kopf).json()
    client.post(f"/api/worker/auftrag/{a['id']}/ergebnis", headers=kopf, json=dict(segmente=segmente))


def _suche(c, text):
    return c.post("/api/suche", json=dict(text=text)).json()


def test_suche(angemeldet, client, worker_kopf):
    c = angemeldet
    g = _geschichte(c, "Das Moped von Heinz")
    _abschreiben(client, worker_kopf)
    andere = _geschichte(c, "Garten", tags=["Äpfel"])

    t = _suche(c, "munster")[g["id"]]
    assert (t["feld"], t["vor"], t["treffer"]) == ("", "In ", "Münster") and t["nach"].startswith(" auf der")
    # ß, Groß/klein, Wortteile; alle Wörter müssen vorkommen, auch in verschiedenen Feldern
    assert _suche(c, "STRASSE")[g["id"]]["treffer"] == "Straße"
    assert _suche(c, "heinz stand")[g["id"]]["nach"].strip() == "mit dem Moped."
    assert list(_suche(c, "moped")) == [g["id"]]
    assert _suche(c, "heinz äpfel") == {} and _suche(c, "gibtsnicht") == {} and _suche(c, "  ") == {}
    assert _suche(c, "apfel")[andere["id"]]["feld"] == "Schlagworte"
    # Bezeichnungen der Felder zählen nicht als Treffer
    assert _suche(c, "schlagworte") == {}
    # Korrigierter Text ist sofort findbar
    datei = g["aufnahmen"][0]["datei"]
    c.put(f"/api/geschichten/{g['id']}/aufnahmen/{datei}/abschrift", json=dict(text="In Bielefeld."))
    assert list(_suche(c, "bielefeld")) == [g["id"]] and _suche(c, "münster") == {}
    client.post("/api/abmelden")
    assert client.post("/api/suche", json=dict(text="heinz")).status_code == 401


def test_ausschnitt_bei_langem_text():
    from smb_server.suche import treffer

    text = "Wort " * 100 + "Süßigkeiten gab es selten. " + "Ende " * 100
    t = treffer([["", text]], ["sussig"])
    assert t["treffer"] == "Süßig" and t["vor"].startswith("… Wort") and t["nach"].startswith("keiten gab") and t["nach"].endswith("Ende …")
    assert len(t["vor"] + t["treffer"] + t["nach"]) < 200
    t = treffer([["", "x" * 500 + "treffer" + "y" * 500]], ["treffer"])
    assert t["treffer"] == "treffer"


def test_archivieren_und_zurueckholen(angemeldet, client, worker_kopf, settings):
    c = angemeldet
    g = _geschichte(c, passiert="1998")
    alt = settings.archiv / g["pfad"]
    assert c.post(f"/api/geschichten/{g['id']}/archivieren").json() == {"ok": True}
    assert c.get("/api/geschichten").json() == [] and c.get(f"/api/geschichten/{g['id']}").status_code == 404
    assert not alt.exists() and _suche(c, "holland") == {}
    # Der Abschreib-Dienst bekommt sie nicht mehr
    assert client.post("/api/worker/auftrag", headers=worker_kopf).status_code == 204

    antwort = c.get("/api/archiviert").json()
    [a] = antwort["geschichten"]
    assert antwort["frist_tage"] == FRIST_TAGE and (a["titel"], a["passiert"], a["n_aufnahmen"], a["frei"]) == ("Holland", "1998", 1, False)
    assert a["frei_ab"] == (dt.date.today() + dt.timedelta(days=FRIST_TAGE)).isoformat()
    [ordner] = (settings.archiv / "anna/archiviert").iterdir()
    assert (ordner / g["aufnahmen"][0]["datei"]).read_bytes() == b"TON"

    # Der Platz ist inzwischen belegt: sie kommt daneben, nichts wird überschrieben
    neu = _geschichte(c, passiert="1998")
    assert c.post(f"/api/archiviert/{g['id']}/wiederherstellen").status_code == 200
    g = c.get(f"/api/geschichten/{g['id']}").json()
    assert g["pfad"] != neu["pfad"] and len(c.get("/api/geschichten").json()) == 2
    assert "archiviert" not in StoryFile.load(settings.archiv / g["pfad"] / "geschichte.md").meta
    assert c.get("/api/archiviert").json()["geschichten"] == []
    assert c.post(f"/api/archiviert/{g['id']}/wiederherstellen").status_code == 404
    # Die fehlende Abschrift wird wieder angefordert
    offen = [client.post("/api/worker/auftrag", headers=worker_kopf).json()["geschichte_id"] for _ in range(2)]
    assert set(offen) == {g["id"], neu["id"]}


def test_endgueltig_loeschen_vor_der_frist(angemeldet, settings):
    c = angemeldet
    g, bleibt = _geschichte(c), _geschichte(c, "Bleibt")
    korb = settings.archiv / "anna/papierkorb"
    korb.mkdir(parents=True)
    (korb / f"{g['id']}_foto.jpg").write_bytes(b"x")
    (korb / f"{bleibt['id']}_foto.jpg").write_bytes(b"x")
    ziel = f"/api/archiviert/{g['id']}/loeschen"
    # Nicht archiviert: lässt sich gar nicht löschen
    assert c.post(ziel, json=dict(bestaetigung="löschen", passwort=PASSWORT)).status_code == 404
    c.post(f"/api/geschichten/{g['id']}/archivieren")
    assert c.post(ziel, json={}).status_code == 422
    assert c.post(ziel, json=dict(passwort=PASSWORT)).status_code == 422
    assert c.post(ziel, json=dict(bestaetigung="löschen")).status_code == 403
    assert c.post(ziel, json=dict(bestaetigung="löschen", passwort="falsch")).status_code == 403
    assert len(c.get("/api/archiviert").json()["geschichten"]) == 1
    assert c.post(ziel, json=dict(bestaetigung="Löschen ", passwort=PASSWORT)).status_code == 200
    assert c.get("/api/archiviert").json()["geschichten"] == []
    assert list((settings.archiv / "anna/archiviert").iterdir()) == []
    assert [p.name for p in korb.iterdir()] == [f"{bleibt['id']}_foto.jpg"]
    assert c.get(f"/api/geschichten/{bleibt['id']}").status_code == 200


@pytest.mark.parametrize("seit, status", [(FRIST_TAGE, 200), (FRIST_TAGE - 1, 422), (None, 422)])
def test_frist(angemeldet, settings, seit, status):
    c = angemeldet
    g = _geschichte(c)
    c.post(f"/api/geschichten/{g['id']}/archivieren")
    [md] = (settings.archiv / "anna/archiviert").glob("*/geschichte.md")
    sf = StoryFile.load(md)
    sf.meta["archiviert"] = (dt.date.today() - dt.timedelta(days=seit)).isoformat() if seit else "kaputt"
    sf.save(md)
    assert c.get("/api/archiviert").json()["geschichten"][0]["frei"] is (status == 200)
    # Nach der Frist reicht die einfache Bestätigung, davor (oder ohne lesbares Datum) nicht
    assert c.post(f"/api/archiviert/{g['id']}/loeschen", json={}).status_code == status
    assert md.exists() is (status != 200)


def test_archiv_nur_angemeldet(client):
    assert client.get("/api/archiviert").status_code == 401
    for p in ("geschichten/x/archivieren", "archiviert/x/wiederherstellen"):
        assert client.post("/api/" + p).status_code == 401
    assert client.post("/api/archiviert/x/loeschen", json=dict(bestaetigung="löschen", passwort=PASSWORT)).status_code == 401
