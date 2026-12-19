import base64

from conftest import PASSWORT, hochladen

from smb_server.index import reindex_all
from smb_shared import StoryFile

SEG = [{"start": 0, "end": 2, "text": "Das war im Sommer 98."}]


def test_anmeldung(client):
    assert client.get("/api/ich").status_code == 401
    assert client.post("/api/anmelden", json={"passwort": "falsch"}).status_code == 401
    assert client.post("/api/anmelden", json={"passwort": "geheim"}).status_code == 200
    assert client.get("/api/ich").json()["user"] == "anna"
    client.post("/api/abmelden")
    assert client.get("/api/ich").status_code == 401


def test_drossel(client):
    for _ in range(10):
        client.post("/api/anmelden", json={"passwort": "falsch"})
    assert client.post("/api/anmelden", json={"passwort": "geheim"}).status_code == 429


def test_upload_fortsetzen(angemeldet):
    c = angemeldet
    r = c.post("/api/uploads", headers={"Tus-Resumable": "1.0.0", "Upload-Length": "10"})
    ort = r.headers["Location"]
    kopf = {"Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream"}
    assert c.patch(ort, content=b"12345", headers=kopf | {"Upload-Offset": "0"}).status_code == 204
    assert c.head(ort).headers["Upload-Offset"] == "5"
    assert c.patch(ort, content=b"xx", headers=kopf | {"Upload-Offset": "0"}).status_code == 409
    assert c.patch(ort, content=b"67890", headers=kopf | {"Upload-Offset": "5"}).status_code == 204
    assert c.head(ort).headers["Upload-Offset"] == "10"


def test_unvollstaendiger_upload_wird_abgelehnt(angemeldet):
    r = angemeldet.post("/api/uploads", headers={"Tus-Resumable": "1.0.0", "Upload-Length": "10"})
    uid = r.headers["Location"].rsplit("/", 1)[1]
    assert angemeldet.post("/api/geschichten", json={"upload_id": uid, "titel": "X"}).status_code == 409


def test_ganzer_ablauf(angemeldet, client, worker_kopf, settings):
    c = angemeldet
    frage = c.get("/api/fragen/heute").json()
    assert frage["offen"] == 2

    uid = hochladen(c, b"AUDIODATEN-0123456789")
    r = c.post(
        "/api/geschichten",
        json={"upload_id": uid, "titel": frage["frage"]["text"], "frage": frage["frage"]["text"], "passiert": "1986"},
    )
    assert r.status_code == 201, r.text
    g = r.json()
    assert g["pfad"].startswith("anna/geschichten/1986/1986_")
    [a] = g["aufnahmen"]
    assert a["abschrift"] == "offen" and a["text"] is None
    assert c.get("/api/fragen/heute").json()["offen"] == 1
    assert c.get("/api/ich").json()["abschriften_offen"] == 1

    # Abschreib-Dienst
    assert client.post("/api/worker/auftrag").status_code == 401
    auftrag = client.post("/api/worker/auftrag", headers=worker_kopf).json()
    assert auftrag["datei"] == a["datei"]
    assert client.get(auftrag["url"], headers=worker_kopf).content == b"AUDIODATEN-0123456789"
    assert client.post("/api/worker/auftrag", headers=worker_kopf).status_code == 204
    r = client.post(
        f"/api/worker/auftrag/{auftrag['id']}/ergebnis", headers=worker_kopf, json={"sprache": "de", "segmente": SEG}
    )
    assert r.status_code == 200, r.text

    g = c.get(f"/api/geschichten/{g['id']}").json()
    [a] = g["aufnahmen"]
    assert a["abschrift"] == "fertig"
    assert a["text"] == "Das war im Sommer 98."
    assert c.get(a["vtt"]).text.startswith("WEBVTT")
    assert c.get("/api/ich").json()["abschriften_offen"] == 0

    # Teilweise abspielen (Range) für Audio/Video im Browser
    r = c.get(a["url"], headers={"Range": "bytes=0-4"})
    assert r.status_code == 206 and r.content == b"AUDIO"

    # Datum ändern: Ordner zieht um, Datei bleibt erreichbar
    g2 = c.patch(f"/api/geschichten/{g['id']}", json={"passiert": "1987-05", "titel": "Erste Erinnerung"}).json()
    assert g2["pfad"] == "anna/geschichten/1987/1987-05_erste-erinnerung"
    assert c.get(g2["aufnahmen"][0]["url"]).status_code == 200
    assert c.patch(f"/api/geschichten/{g['id']}", json={"passiert": "Sommer"}).status_code == 422

    # Zweite Aufnahme dazu
    uid = hochladen(c, b"VIDEO", mime="video/mp4")
    g3 = c.post(f"/api/geschichten/{g['id']}/aufnahmen", json={"upload_id": uid}).json()
    assert [x["typ"] for x in g3["aufnahmen"]] == ["audio", "video"]

    assert [x["titel"] for x in c.get("/api/geschichten").json()] == ["Erste Erinnerung"]

    # Abschrift von Hand korrigieren; die noch offene Video-Abschrift nicht
    url = f"/api/geschichten/{g['id']}/aufnahmen/{a['datei']}/abschrift"
    g4 = c.put(url, json={"text": "Das war im Sommer 88.\n\nMit Erika."}).json()
    assert g4["aufnahmen"][0]["text"] == "Das war im Sommer 88.\n\nMit Erika."
    assert c.get(a["vtt"]).text.startswith("WEBVTT")
    video = g3["aufnahmen"][1]["datei"]
    assert c.put(f"/api/geschichten/{g['id']}/aufnahmen/{video}/abschrift", json={"text": "x"}).status_code == 409
    assert c.put(f"/api/geschichten/{g['id']}/aufnahmen/gibtsnicht.webm/abschrift", json={"text": "x"}).status_code == 404


def test_namensliste_geht_an_whisper(angemeldet, client, worker_kopf):
    assert angemeldet.get("/api/namen").json() == {"namen": []}
    r = angemeldet.put("/api/namen", json={"namen": ["Müller", "Erika, Mia", "Müller"]})
    assert r.json() == {"namen": ["Müller", "Erika", "Mia"]}
    uid = hochladen(angemeldet, b"AUDIO")
    angemeldet.post("/api/geschichten", json={"upload_id": uid, "titel": "Wer ich bin"})
    a = client.post("/api/worker/auftrag", headers=worker_kopf).json()
    assert a["hinweis"] == "Wer ich bin. Namen: Müller, Erika, Mia."


def test_intro_frage_zuerst(angemeldet, settings):
    (settings.fragen / "00-start.md").write_text("# Kindheit\n\n- Stell dich kurz vor.\n")
    assert angemeldet.get("/api/fragen/heute").json()["frage"]["text"] == "Stell dich kurz vor."
    assert angemeldet.get("/api/fragen/heute?ueberspringen=1").json()["frage"]["text"] != "Stell dich kurz vor."
    uid = hochladen(angemeldet, b"AUDIO")
    g = angemeldet.post("/api/geschichten", json={"upload_id": uid, "titel": "Ich", "frage": "Stell dich kurz vor."})
    assert g.json()["kategorie"] == "Kindheit"
    assert angemeldet.get("/api/fragen/heute").json()["frage"]["text"] != "Stell dich kurz vor."
    assert angemeldet.get("/api/kategorien").json()["kategorien"] == ["Kindheit"]


def test_kategorie_und_tags(angemeldet, client, worker_kopf):
    uid = hochladen(angemeldet, b"AUDIO")
    r = angemeldet.post(
        "/api/geschichten", json={"upload_id": uid, "titel": "Frei", "kategorie": "Kindheit", "tags": ["#Opa", "opa", "Garten"]}
    )
    g = r.json()
    assert (g["kategorie"], g["tags"]) == ("Kindheit", ["Opa", "Garten"])
    assert angemeldet.post(
        "/api/geschichten", json={"upload_id": hochladen(angemeldet, b"A"), "titel": "x", "kategorie": "Quatsch"}
    ).status_code == 422
    g = angemeldet.patch(f"/api/geschichten/{g['id']}", json={"kategorie": None, "tags": ["Urlaub"]}).json()
    assert (g["kategorie"], g["tags"]) == (None, ["Urlaub"])
    [eintrag] = angemeldet.get("/api/geschichten").json()
    assert eintrag["tags"] == ["Urlaub"] and eintrag["kategorie"] is None
    assert angemeldet.get("/api/kategorien").json()["tags"] == ["Urlaub"]

    # Erst abschreiben; ein alter Worker bekommt danach keine Tag-Aufträge
    a = client.post("/api/worker/auftrag?arten=abschrift,tags", headers=worker_kopf).json()
    assert a["art"] == "abschrift"
    client.post(f"/api/worker/auftrag/{a['id']}/ergebnis", headers=worker_kopf, json={"segmente": SEG})
    assert client.post("/api/worker/auftrag", headers=worker_kopf).status_code == 204

    # Dann einordnen: nur leere Felder werden gefüllt, unbekannte Kategorien verworfen
    t = client.post("/api/worker/auftrag?arten=abschrift,tags", headers=worker_kopf).json()
    assert t["art"] == "tags" and t["text"] == "Das war im Sommer 98." and t["kategorien"] == ["Kindheit"]
    assert t["tags_bekannt"] == ["Urlaub"]
    client.post(
        f"/api/worker/auftrag/{t['id']}/ergebnis", headers=worker_kopf, json={"kategorie": "Kindheit", "tags": ["Sommer"]}
    )
    g = angemeldet.get(f"/api/geschichten/{g['id']}").json()
    assert (g["kategorie"], g["tags"]) == ("Kindheit", ["Urlaub"])
    assert client.post("/api/worker/auftrag?arten=abschrift,tags", headers=worker_kopf).status_code == 204


def _abarbeiten(client, worker_kopf, art, **ergebnis):
    a = client.post("/api/worker/auftrag?arten=abschrift,tags,nachfragen", headers=worker_kopf).json()
    assert a["art"] == art, a
    r = client.post(f"/api/worker/auftrag/{a['id']}/ergebnis", headers=worker_kopf, json=ergebnis)
    assert r.status_code == 200, r.text
    return a


def _gast_hochladen(c, token, inhalt=b"GAST", mime="audio/webm"):
    meta = f"filetype {base64.b64encode(mime.encode()).decode()}"
    kopf = {"Tus-Resumable": "1.0.0", "X-Einladung": token}
    r = c.post("/api/uploads", headers=kopf | {"Upload-Length": str(len(inhalt)), "Upload-Metadata": meta})
    assert r.status_code == 201, r.text
    ort = r.headers["Location"]
    r = c.patch(ort, content=inhalt, headers=kopf | {"Upload-Offset": "0", "Content-Type": "application/offset+octet-stream"})
    assert r.status_code == 204, r.text
    return ort.rsplit("/", 1)[1]


def test_einladung(angemeldet, client, worker_kopf, settings):
    c = angemeldet
    g = c.post("/api/geschichten", json={"upload_id": hochladen(c, b"A"), "titel": "Holland", "passiert": "1998"}).json()
    e = c.post("/api/einladungen", json={"name": " Thomas ", "frage": "Wie hast du Holland erlebt?", "geschichte_id": g["id"]}).json()
    assert (e["name"], e["geschichte_titel"], e["aktiv"], e["antworten"]) == ("Thomas", "Holland", True, 0)
    frei = c.post("/api/einladungen", json={"name": "Sven", "frage": "Wie war unsere Schulzeit?"}).json()
    assert [x["id"] for x in c.get(f"/api/einladungen?geschichte_id={g['id']}").json()] == [e["id"]]
    assert len(c.get("/api/einladungen").json()) == 2
    assert c.post("/api/einladungen", json={"name": "X", "frage": "?", "geschichte_id": "gibtsnicht"}).status_code == 404

    # Ab hier als Gast: ohne Sitzung
    from fastapi.testclient import TestClient

    gast = TestClient(client.app)
    assert gast.get("/api/geschichten").status_code == 401
    assert gast.get("/api/einladung/falsch-falsch-falsch-falsch").status_code == 404
    info = gast.get(f"/api/einladung/{e['token']}").json()
    assert info == {"von": "Anna", "name": "Thomas", "frage": "Wie hast du Holland erlebt?", "antworten": 0}
    # Hochladen nur mit Einladung
    assert gast.post("/api/uploads", headers={"Tus-Resumable": "1.0.0", "Upload-Length": "4"}).status_code == 401
    uid = _gast_hochladen(gast, e["token"])
    antwort = {"upload_id": uid, "name": "Thomas M.", "zustimmung": False}
    assert gast.post(f"/api/einladung/{e['token']}/antwort", json=antwort).status_code == 422
    # Der Upload gehört zur Einladung, nicht zu einer anderen
    assert gast.post(f"/api/einladung/{frei['token']}/antwort", json=antwort | {"zustimmung": True}).status_code == 404
    assert gast.post(f"/api/einladung/{e['token']}/antwort", json=antwort | {"zustimmung": True}).json()["antworten"] == 1

    a = c.get(f"/api/geschichten/{g['id']}").json()["aufnahmen"]
    assert [x["von"] for x in a] == ["anna", "Thomas M."]
    sf = StoryFile.load(settings.archiv / "anna/geschichten/1998/1998_holland/geschichte.md")
    assert sf.aufnahmen[1]["gast"] is True and str(sf.aufnahmen[1]["einladung"]) == str(e["id"]) and sf.aufnahmen[1]["zustimmung"]
    assert sf.aufnahmen[1]["datei"].endswith("_thomas-m.webm") and "## Thomas M. erzählt am" in sf.body

    # Freie Frage: neue Geschichte, ohne KI-Nachfragen; weitere Antworten kommen dazu
    for inhalt in (b"S1", b"S2"):
        uid = _gast_hochladen(gast, frei["token"], inhalt)
        gast.post(f"/api/einladung/{frei['token']}/antwort", json={"upload_id": uid, "zustimmung": True})
    neu = [x for x in c.get("/api/geschichten").json() if x["id"] != g["id"]]
    assert len(neu) == 1 and neu[0]["titel"] == "Sven: Wie war unsere Schulzeit?" and neu[0]["n_aufnahmen"] == 2
    assert c.get(f"/api/geschichten/{neu[0]['id']}").json()["nachfragen_modus"] == "aus"
    assert c.get("/api/einladungen").json()[0]["geschichte_id"] == neu[0]["id"]

    # Bilder sind keine Antwort
    uid = _gast_hochladen(gast, frei["token"], b"BILD", "image/png")
    assert gast.post(f"/api/einladung/{frei['token']}/antwort", json={"upload_id": uid, "zustimmung": True}).status_code == 415

    # Widerrufen: Link geht nicht mehr
    assert c.post(f"/api/einladungen/{e['id']}/widerrufen").json()["aktiv"] is False
    assert gast.get(f"/api/einladung/{e['token']}").status_code == 410
    assert gast.post("/api/uploads", headers={"Tus-Resumable": "1.0.0", "Upload-Length": "4", "X-Einladung": e["token"]}).status_code == 410


def test_anmeldesperre_nicht_umgehbar(client):
    # Ausgedachte Adressen vorne in X-Forwarded-For helfen nicht: es zählt der letzte Eintrag
    for i in range(10):
        r = client.post("/api/anmelden", json={"passwort": "falsch"}, headers={"X-Forwarded-For": f"10.0.0.{i}, 1.2.3.4"})
        assert r.status_code == 401
    r = client.post("/api/anmelden", json={"passwort": PASSWORT}, headers={"X-Forwarded-For": "10.9.9.9, 1.2.3.4"})
    assert r.status_code == 429
    assert client.post("/api/anmelden", json={"passwort": PASSWORT}, headers={"X-Forwarded-For": "5.6.7.8"}).status_code == 200


def _personen_auftrag(client, worker_kopf, **ergebnis):
    a = client.post("/api/worker/auftrag?arten=personen", headers=worker_kopf).json()
    assert a["art"] == "personen", a
    assert client.post(f"/api/worker/auftrag/{a['id']}/ergebnis", headers=worker_kopf, json=ergebnis).status_code == 200
    return a


def test_personen_und_orte(angemeldet, client, worker_kopf, settings):
    c = angemeldet
    g1 = c.post("/api/geschichten", json={"upload_id": hochladen(c, b"A"), "titel": "Holland", "passiert": "1998"}).json()
    g2 = c.post("/api/geschichten", json={"upload_id": hochladen(c, b"B"), "titel": "Kochen"}).json()
    _abarbeiten(client, worker_kopf, "abschrift", segmente=SEG)
    _abarbeiten(client, worker_kopf, "abschrift", segmente=SEG)
    a = _personen_auftrag(client, worker_kopf, personen=["Thomas", "Mama"], orte=["Zandvoort"])
    assert a["erzaehler"] and a["personen_bekannt"] == [] and a["text"] == "Das war im Sommer 98."
    _personen_auftrag(client, worker_kopf, personen=["Mutter"], orte=[])
    assert client.post("/api/worker/auftrag?arten=personen", headers=worker_kopf).status_code == 204
    assert c.get(f"/api/geschichten/{g1['id']}").json()["personen"] == ["Thomas", "Mama"]

    liste = c.get("/api/verzeichnis/personen").json()
    assert [(e["name"], e["n"], e["seite"]) for e in liste] == [("Mama", 1, False), ("Mutter", 1, False), ("Thomas", 1, False)]
    assert c.get("/api/verzeichnis/katzen").status_code == 404

    # Mama und Mutter sind dieselbe: zusammenführen, danach zählt beides bei "Mutter"
    e = c.post("/api/verzeichnis/personen/eintrag/zusammenfuehren?name=Mama", json={"nach": "Mutter"}).json()
    assert e["name"] == "Mutter" and e["auch"] == ["Mama"] and [g["id"] for g in e["geschichten"]] == [g1["id"], g2["id"]]
    assert e["mit_personen"] == ["Thomas"] and e["mit_orte"] == ["Zandvoort"]
    e = c.put("/api/verzeichnis/personen/eintrag?name=Mama", json={"name": "Erika", "beziehung": "Mutter", "notiz": "Backte gern."}).json()
    assert (e["name"], e["auch"], e["beziehung"], e["seite"]) == ("Erika", ["Mama", "Mutter"], "Mutter", True)
    assert (settings.archiv / "anna/personen/erika.md").exists()
    assert [(x["name"], x["n"]) for x in c.get("/api/verzeichnis/personen").json()] == [("Erika", 2), ("Thomas", 1)]
    assert c.get("/api/verzeichnis/personen/eintrag?name=mutter").json()["name"] == "Erika"
    assert c.put("/api/verzeichnis/personen/eintrag?name=Thomas", json={"name": "Erika"}).status_code == 422

    # Ort ohne Geschichte, nur mit eigener Seite
    c.put("/api/verzeichnis/orte/eintrag?name=Münster", json={"notiz": "Gibt es doch."})
    assert [(x["name"], x["n"]) for x in c.get("/api/verzeichnis/orte").json()] == [("Zandvoort", 1), ("Münster", 0)]

    # Namen aus dem Verzeichnis helfen beim Abschreiben (Verwandtschaftswörter nicht)
    c.post(f"/api/geschichten/{g2['id']}/aufnahmen", json={"upload_id": hochladen(c, b"C")})
    a = client.post("/api/worker/auftrag?arten=abschrift", headers=worker_kopf).json()
    assert "Erika" in a["hinweis"] and "Thomas" in a["hinweis"] and "Münster" in a["hinweis"]
    assert "Mutter" not in a["hinweis"]
    client.post(f"/api/worker/auftrag/{a['id']}/ergebnis", headers=worker_kopf, json={"segmente": SEG})
    # Neue Aufnahme: noch einmal erkennen, mit den bekannten Namen
    a = _personen_auftrag(client, worker_kopf, personen=["Erika", "Thomas"], orte=[])
    assert a["personen_bekannt"][0] == "Erika (Mutter) (auch: Mama, Mutter)"
    assert c.get(f"/api/geschichten/{g2['id']}").json()["personen"] == ["Mutter", "Erika", "Thomas"]

    # Von Hand ändern
    g = c.patch(f"/api/geschichten/{g1['id']}", json={"personen": ["Thomas"], "orte": ["Zandvoort", "Amsterdam"]}).json()
    assert (g["personen"], g["orte"]) == (["Thomas"], ["Zandvoort", "Amsterdam"])


def test_nachfragen(angemeldet, client, worker_kopf):
    c = angemeldet
    g = c.post("/api/geschichten", json={"upload_id": hochladen(c, b"A"), "titel": "Erstes Date"}).json()
    _abarbeiten(client, worker_kopf, "abschrift", segmente=SEG)
    _abarbeiten(client, worker_kopf, "tags", tags=["Date"])
    a = _abarbeiten(client, worker_kopf, "nachfragen", fragen=["Wer war Klaus?", "Wer war Klaus?", "Was gab es zu essen?"])
    assert a["text"] == "Das war im Sommer 98." and a["sensibel_pruefen"] is True and a["bisherige"] == []

    g = c.get(f"/api/geschichten/{g['id']}").json()
    assert [n["text"] for n in g["nachfragen"]] == ["Wer war Klaus?", "Was gab es zu essen?"]
    offen = c.get("/api/nachfragen").json()
    assert [(n["titel"], n["text"]) for n in offen] == [("Erstes Date", "Wer war Klaus?"), ("Erstes Date", "Was gab es zu essen?")]

    # Verwerfen
    klaus, essen = g["nachfragen"]
    g = c.post(f"/api/geschichten/{g['id']}/nachfragen/{essen['id']}/verwerfen").json()
    assert [n["text"] for n in g["nachfragen"]] == ["Wer war Klaus?"]

    # Beantworten: neue Aufnahme an derselben Geschichte, Frage steht darüber
    g = c.post(f"/api/geschichten/{g['id']}/aufnahmen", json={"upload_id": hochladen(c, b"B"), "nachfrage_id": klaus["id"]}).json()
    assert g["nachfragen"] == [] and g["aufnahmen"][1]["nachfrage"] == "Wer war Klaus?"
    _abarbeiten(client, worker_kopf, "abschrift", segmente=[{"start": 0, "end": 1, "text": "Mein Kumpel."}])
    g = c.get(f"/api/geschichten/{g['id']}").json()
    assert g["aufnahmen"][1]["text"] == "Mein Kumpel."

    # Danach fragt die KI erneut, kennt aber die alten Fragen
    a = _abarbeiten(client, worker_kopf, "nachfragen", fragen=["Was gab es zu essen?", "Wo war das?"])
    assert "Nachfrage: Wer war Klaus?\nAntwort: Mein Kumpel." in a["text"]
    assert a["bisherige"] == ["Wer war Klaus?", "Was gab es zu essen?"]
    g = c.get(f"/api/geschichten/{g['id']}").json()
    assert [n["text"] for n in g["nachfragen"]] == ["Wo war das?"]
    assert client.post("/api/worker/auftrag?arten=abschrift,tags,nachfragen", headers=worker_kopf).status_code == 204


def _jpeg(breite=2000, hoehe=1000, datum="1998:07:12 14:30:00") -> bytes:
    import io

    from PIL import Image

    bild = Image.new("RGB", (breite, hoehe), (200, 120, 40))
    exif = Image.Exif()
    exif.get_ifd(0x8769)[36867] = datum
    puffer = io.BytesIO()
    bild.save(puffer, "JPEG", exif=exif)
    return puffer.getvalue()


def test_fotos(angemeldet, settings):
    import io

    from PIL import Image

    c = angemeldet
    g = c.post("/api/geschichten", json={"upload_id": hochladen(c, b"A"), "titel": "Holland"}).json()
    jpeg = _jpeg()
    uid = hochladen(c, jpeg, mime="image/jpeg", stueck=1 << 16)
    g = c.post(f"/api/geschichten/{g['id']}/fotos", json={"upload_id": uid, "beschreibung": "Am Strand"}).json()
    [f] = g["fotos"]
    assert (f["beschreibung"], f["aufgenommen"]) == ("Am Strand", "1998-07-12")
    assert c.get(f["url"]).content == jpeg

    klein = Image.open(io.BytesIO(c.get(f["vorschau"]).content))
    assert klein.size == (400, 200)
    assert Image.open(io.BytesIO(c.get(f["gross"]).content)).size == (1600, 800)
    assert c.get(f["vorschau"].replace("g=400", "g=999")).status_code == 404
    [eintrag] = c.get("/api/geschichten").json()
    assert eintrag["titelbild"] == f["vorschau"]

    # Kein Bild: abgelehnt
    uid = hochladen(c, b"kein bild", mime="audio/webm")
    assert c.post(f"/api/geschichten/{g['id']}/fotos", json={"upload_id": uid}).status_code == 415

    g = c.patch(f"/api/geschichten/{g['id']}/fotos/{f['datei']}", json={"beschreibung": "Zandvoort"}).json()
    assert g["fotos"][0]["beschreibung"] == "Zandvoort"
    g = c.delete(f"/api/geschichten/{g['id']}/fotos/{f['datei']}").json()
    assert g["fotos"] == [] and c.get(f["url"]).status_code == 404
    assert (settings.archiv / "anna/papierkorb" / f"{g['id']}_{f['datei']}").read_bytes() == jpeg
    assert c.get("/api/geschichten").json()[0]["titelbild"] is None


def test_leere_abschrift_geht_nicht_ans_modell(angemeldet, client, worker_kopf):
    g = angemeldet.post("/api/geschichten", json={"upload_id": hochladen(angemeldet, b"A"), "titel": "Stille"}).json()
    _abarbeiten(client, worker_kopf, "abschrift", segmente=[])
    a = angemeldet.get(f"/api/geschichten/{g['id']}").json()["aufnahmen"][0]
    assert a["abschrift"] == "fertig" and a["text"] is None
    # Abschrift fertig, aber Tags, Personen und Nachfragen stehen noch aus
    assert angemeldet.get(f"/api/geschichten/{g['id']}").json()["in_arbeit"] is True
    t = _abarbeiten(client, worker_kopf, "tags")
    assert t["text"] == ""
    _personen_auftrag(client, worker_kopf)
    _abarbeiten(client, worker_kopf, "nachfragen")
    assert angemeldet.get(f"/api/geschichten/{g['id']}").json()["in_arbeit"] is False


def test_nachfragen_belastend_und_aus(angemeldet, client, worker_kopf):
    c = angemeldet
    g = c.post("/api/geschichten", json={"upload_id": hochladen(c, b"A"), "titel": "Abschied"}).json()
    _abarbeiten(client, worker_kopf, "abschrift", segmente=SEG)
    _abarbeiten(client, worker_kopf, "tags")
    _abarbeiten(client, worker_kopf, "nachfragen", sensibel=True, fragen=["Wie ging es dir?"])
    g = c.get(f"/api/geschichten/{g['id']}").json()
    assert g["nachfragen"] == [] and g["ki_sensibel"] is True

    # Ausdrücklich gewünscht: KI fragt erneut, ohne Prüfung
    g = c.patch(f"/api/geschichten/{g['id']}", json={"nachfragen_modus": "an"}).json()
    assert g["nachfragen_modus"] == "an" and g["ki_sensibel"] is False
    a = _abarbeiten(client, worker_kopf, "nachfragen", fragen=["Wo war das?"])
    assert a["sensibel_pruefen"] is False

    # Aus: keine weiteren Aufträge, auch nach einer Ergänzung
    c.patch(f"/api/geschichten/{g['id']}", json={"nachfragen_modus": "aus"})
    c.post(f"/api/geschichten/{g['id']}/aufnahmen", json={"upload_id": hochladen(c, b"B")})
    _abarbeiten(client, worker_kopf, "abschrift", segmente=SEG)
    assert client.post("/api/worker/auftrag?arten=abschrift,tags,nachfragen", headers=worker_kopf).status_code == 204
    assert c.patch(f"/api/geschichten/{g['id']}", json={"nachfragen_modus": "egal"}).status_code == 422


def test_nach_fehler_erst_spaeter_wiederholen(angemeldet, client, worker_kopf):
    uid = hochladen(angemeldet, b"KAPUTT")
    angemeldet.post("/api/geschichten", json={"upload_id": uid, "titel": "Kaputt"})
    a = client.post("/api/worker/auftrag", headers=worker_kopf).json()
    client.post(f"/api/worker/auftrag/{a['id']}/fehler", headers=worker_kopf, json={"fehler": "x"})
    assert client.post("/api/worker/auftrag", headers=worker_kopf).status_code == 204


def test_fehlversuche_und_neu_starten(angemeldet, client, worker_kopf, monkeypatch):
    import smb_server.app

    monkeypatch.setattr(smb_server.app, "WIEDERHOLEN_NACH", 0)
    uid = hochladen(angemeldet, b"KAPUTT")
    g = angemeldet.post("/api/geschichten", json={"upload_id": uid, "titel": "Kaputt"}).json()
    datei = g["aufnahmen"][0]["datei"]
    assert angemeldet.post(f"/api/geschichten/{g['id']}/aufnahmen/{datei}/neu-abschreiben").status_code == 409
    for i in range(3):
        a = client.post("/api/worker/auftrag", headers=worker_kopf).json()
        r = client.post(f"/api/worker/auftrag/{a['id']}/fehler", headers=worker_kopf, json={"fehler": "x"}).json()
        assert r["endgueltig"] == (i == 2)
    assert client.post("/api/worker/auftrag", headers=worker_kopf).status_code == 204
    g = angemeldet.get(f"/api/geschichten/{g['id']}").json()
    assert g["aufnahmen"][0]["abschrift"] == "fehler"

    g = angemeldet.post(f"/api/geschichten/{g['id']}/aufnahmen/{datei}/neu-abschreiben").json()
    assert g["aufnahmen"][0]["abschrift"] == "offen"
    assert client.post("/api/worker/auftrag", headers=worker_kopf).json()["datei"] == datei


def test_handaenderung_wird_eingelesen(angemeldet, settings):
    uid = hochladen(angemeldet, b"X")
    g = angemeldet.post("/api/geschichten", json={"upload_id": uid, "titel": "Alt"}).json()
    md = settings.archiv / g["pfad"] / "geschichte.md"
    md.write_text(md.read_text().replace("titel: Alt", "titel: Neu von Hand"))
    from smb_server.db import DB
    from smb_shared import Archive

    reindex_all(DB(settings.daten / "index.sqlite"), Archive(settings.archiv))
    assert angemeldet.get("/api/geschichten").json()[0]["titel"] == "Neu von Hand"


def test_fremde_dateien_nicht_erreichbar(angemeldet, settings):
    uid = hochladen(angemeldet, b"X")
    g = angemeldet.post("/api/geschichten", json={"upload_id": uid, "titel": "X"}).json()
    assert angemeldet.get(f"/api/geschichten/{g['id']}/dateien/geschichte.md").status_code == 404
    assert angemeldet.get(f"/api/geschichten/{g['id']}/dateien/..%2F..%2F..%2FLIES-MICH-ZUERST.md").status_code == 404


def test_worker_token_wird_einmal_erzeugt(tmp_path, monkeypatch):
    from smb_server.config import Settings

    monkeypatch.setenv("SMB_PASSWORT_HASH", "x")
    monkeypatch.delenv("SMB_WORKER_TOKEN", raising=False)
    monkeypatch.setenv("SMB_DATEN", str(tmp_path / "daten"))
    a = Settings.from_env().worker_token
    assert len(a) == 64 and Settings.from_env().worker_token == a
    assert (tmp_path / "daten/worker-token").stat().st_mode & 0o077 == 0
    # Ein gesetztes Token hat Vorrang (bestehende Installationen)
    monkeypatch.setenv("SMB_WORKER_TOKEN", "fest")
    assert Settings.from_env().worker_token == "fest"


def test_ki_status_aus_worker_meldung(angemeldet, client, worker_kopf):
    import json as _json

    assert angemeldet.get("/api/ki-status").json()["zeit"] is None
    meldung = {"abschrift": {"art": "lokal", "modell": "large-v3-turbo", "geraet": "cuda", "extern": False, "boese": "x"},
               "ki": {"art": "openai", "host": "api.mistral.ai", "modell": "mistral-small", "extern": True}}
    client.post("/api/worker/auftrag", headers={**worker_kopf, "X-SMB-Anbieter": _json.dumps(meldung)})
    stand = angemeldet.get("/api/ki-status").json()
    assert stand["zeit"] and stand["ki"]["host"] == "api.mistral.ai" and stand["ki"]["extern"] is True
    assert "boese" not in stand["abschrift"]
    # Unsinn im Kopf stört nicht
    assert client.post("/api/worker/auftrag", headers={**worker_kopf, "X-SMB-Anbieter": "{kaputt"}).status_code == 204
