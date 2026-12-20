import pytest

from conftest import hochladen
from smb_server import fragen as fk

FRUEH = "Was ist deine früheste Erinnerung?"


def texte(k):
    return {a["name"]: [f["text"] for f in a["fragen"]] for a in k["abschnitte"]}


def geschichte(c, **felder):
    r = c.post("/api/geschichten", json={"upload_id": hochladen(c, b"AUDIO"), "titel": "T", **felder})
    assert r.status_code == 201, r.text
    return r.json()


def test_lesen_ist_nachsichtig():
    a = fk.lesen("\ufeff## Reisen\r\n* Wohin?\r\n1. Mit  wem?\r\n\r\nNotiz ohne Strich\r\n# Schule\r\n- (zuerst) Wann?\r\n# reisen\r\n- wohin?\r\n- Womit?")
    assert [(x.name, [(f.text, f.zuerst) for f in x.fragen]) for x in a] == [
        ("Reisen", [("Wohin?", False), ("Mit wem?", False), ("Womit?", False)]),
        ("Schule", [("Wann?", True)]),
    ]
    # Einfache Textdatei, eine Frage pro Zeile
    assert [(x.name, len(x.fragen)) for x in fk.lesen("Wer?\nWas?\n")] == [(fk.EIGENE, 2)]


def test_schreiben_und_lesen_sind_umkehrbar():
    a = fk.lesen("# A\n- (zuerst) Eins?\n- Zwei?\n# Leer\n")
    assert fk.lesen(fk.schreiben(a)) == a


def test_zu_lange_frage():
    with pytest.raises(ValueError):
        fk.lesen("- " + "x" * 501)


def test_mitgelieferter_katalog_ueberlebt_export_und_import():
    from pathlib import Path

    alle = fk.lade_fragen(Path(__file__).parents[2] / "fragen")
    zurueck = [f for a in fk.lesen(fk.schreiben(fk.gliedern(alle))) for f in a.fragen]
    assert len(alle) > 150
    assert {(f.text, f.abschnitt, f.zuerst) for f in zurueck} == {(f.text, f.abschnitt, f.zuerst) for f in alle}


def test_bearbeiten_und_zuruecksetzen(angemeldet, settings):
    c = angemeldet
    k = c.get("/api/katalog").json()
    assert not k["eigener"] and k["fehlende"] == 0 and FRUEH in texte(k)["Kindheit"]
    geschichte(c, frage=FRUEH)
    k = c.put(
        "/api/katalog",
        json={"abschnitte": [{"name": "Kindheit", "fragen": [{"text": FRUEH}]}, {"name": "Garten", "fragen": [{"text": "Was wächst?", "zuerst": True}]}]},
    ).json()
    assert k["eigener"] and k["fehlende"] == 1
    assert k["abschnitte"][0]["fragen"][0]["beantwortet"]
    assert "(zuerst) Was wächst?" in (settings.archiv / "anna/fragen.md").read_text()
    h = c.get("/api/fragen/heute").json()
    assert (h["frage"]["text"], h["offen"], h["gesamt"]) == ("Was wächst?", 1, 2)
    assert c.get("/api/kategorien").json()["kategorien"] == ["Kindheit", "Garten"]
    # Frage aus dem eigenen Katalog bestimmt die Kategorie
    assert geschichte(c, frage="Was wächst?")["kategorie"] == "Garten"
    assert c.post("/api/katalog/standard").json()["fehlende"] == 0
    k = c.delete("/api/katalog").json()
    assert not k["eigener"] and "Garten" not in texte(k)
    assert not (settings.archiv / "anna/fragen.md").exists()
    assert len(list((settings.archiv / "anna/papierkorb").glob("fragen-*.md"))) == 1


def test_geloeschter_abschnitt_bleibt_als_kategorie_gueltig(angemeldet):
    c = angemeldet
    g = geschichte(c, kategorie="Kindheit")
    c.put("/api/katalog", json={"abschnitte": [{"name": "Garten", "fragen": [{"text": "Was?"}]}]})
    assert c.get("/api/kategorien").json()["kategorien"] == ["Garten", "Kindheit"]
    assert c.patch(f"/api/geschichten/{g['id']}", json={"titel": "Neu", "kategorie": "Kindheit"}).status_code == 200
    assert c.patch(f"/api/geschichten/{g['id']}", json={"kategorie": "Gibtsnicht"}).status_code == 422


def test_export_und_import(angemeldet, settings):
    c = angemeldet
    r = c.get("/api/katalog/export")
    assert "attachment" in r.headers["content-disposition"] and FRUEH in r.text
    neu = f"# Garten\n- Was wächst?\n# Kindheit\n- {FRUEH}\n"
    v = c.post("/api/katalog/import", json={"text": neu, "modus": "pruefen"}).json()
    assert (v["fragen"], v["abschnitte"], v["neu"], v["katalog"]["eigener"]) == (2, 2, 1, False)
    k = c.post("/api/katalog/import", json={"text": neu, "modus": "ergaenzen"}).json()["katalog"]
    assert len(texte(k)["Kindheit"]) == 2 and texte(k)["Garten"] == ["Was wächst?"]
    k = c.post("/api/katalog/import", json={"text": neu, "modus": "ersetzen"}).json()["katalog"]
    assert texte(k) == {"Garten": ["Was wächst?"], "Kindheit": [FRUEH]}
    assert len(list((settings.archiv / "anna/papierkorb").glob("fragen-*.md"))) == 1
    assert c.post("/api/katalog/import", json={"text": "# Nur Überschrift", "modus": "ersetzen"}).status_code == 422
    assert texte(c.get("/api/katalog").json()) == texte(k)


def test_nur_angemeldet(client):
    for methode, pfad in (("GET", ""), ("PUT", ""), ("DELETE", ""), ("POST", "/standard"), ("GET", "/export"), ("POST", "/import")):
        assert client.request(methode, f"/api/katalog{pfad}", json={}).status_code == 401
