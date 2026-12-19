import datetime as dt

import pytest

from smb_shared import Archive, StoryFile, slugify
from smb_shared.archive import absaetze, to_vtt, whisper_hinweis
from smb_shared.storyfile import PLATZHALTER

SEG = [
    {"start": 0.0, "end": 2.5, "text": " Das war im Sommer 98."},
    {"start": 2.6, "end": 4.0, "text": " Ich hatte gerade den Führerschein."},
    {"start": 7.0, "end": 9.0, "text": " Dann sind wir los."},
]


def test_slugify():
    assert slugify("Hollandfahrt mit Thomas Müller!") == "hollandfahrt-mit-thomas-mueller"
    assert slugify("Größe & Spaß") == "groesse-spass"
    assert slugify("???") == "ohne-titel"


def test_vtt_und_absaetze():
    vtt = to_vtt(SEG)
    assert vtt.startswith("WEBVTT\n\n1\n00:00:00.000 --> 00:00:02.500\nDas war im Sommer 98.")
    assert absaetze(SEG) == (
        "Das war im Sommer 98. Ich hatte gerade den Führerschein.\n\nDann sind wir los."
    )


def test_roundtrip_typen():
    text = "---\nid: abc\ntitel: X\npassiert: 1998\nerstellt: 2026-12-18\n---\n\n# X\n"
    sf = StoryFile.parse(text)
    assert sf.meta["passiert"] == "1998"
    assert sf.meta["erstellt"] == "2026-12-18"
    assert StoryFile.parse(sf.dump()).meta == sf.meta


def _wav(tmp_path, name="in.wav"):
    p = tmp_path / name
    p.write_bytes(b"RIFF-test")
    return p


def test_geschichte_anlegen_aufnahme_abschrift(tmp_path):
    a = Archive(tmp_path / "archiv")
    ordner = a.create_story("anna", "Hollandfahrt mit Thomas", "1998-07", frage="Erster Urlaub?")
    assert ordner == tmp_path / "archiv/anna/geschichten/1998/1998-07_hollandfahrt-mit-thomas"

    datei = a.add_recording(ordner, _wav(tmp_path), "audio/webm;codecs=opus", "anna", "Anna", dt.date(2026, 12, 18))
    assert datei == "2026-12-18_anna.webm"
    assert (ordner / datei).read_bytes() == b"RIFF-test"
    sf = StoryFile.load(ordner / "geschichte.md")
    assert sf.aufnahme(datei)["abschrift"] == "offen"
    assert PLATZHALTER in sf.body
    assert "## Anna erzählt am 18.12.2026" in sf.body

    a.set_transcript(ordner, datei, SEG, "de")
    sf = StoryFile.load(ordner / "geschichte.md")
    assert sf.aufnahme(datei)["abschrift"] == "fertig"
    assert (ordner / "2026-12-18_anna.vtt").exists()
    assert sf.abschrift_text(datei).startswith("Das war im Sommer 98.")
    assert PLATZHALTER not in sf.body


def test_handarbeit_wird_nicht_ueberschrieben(tmp_path):
    a = Archive(tmp_path)
    ordner = a.create_story("anna", "Test")
    datei = a.add_recording(ordner, _wav(tmp_path), "audio/webm", "anna", "Anna")
    md = ordner / "geschichte.md"
    md.write_text(md.read_text().replace(PLATZHALTER, "Von Hand geschrieben."))
    a.set_transcript(ordner, datei, SEG)
    sf = StoryFile.load(md)
    assert sf.abschrift_text(datei) == "Von Hand geschrieben."
    assert sf.aufnahme(datei)["abschrift"] == "fertig"


def test_abschrift_korrigieren(tmp_path):
    a = Archive(tmp_path)
    ordner = a.create_story("anna", "Test")
    datei = a.add_recording(ordner, _wav(tmp_path), "audio/webm", "anna", "Anna")
    with pytest.raises(ValueError):
        a.edit_transcript(ordner, datei, "zu früh")
    a.set_transcript(ordner, datei, SEG)
    a.edit_transcript(ordner, datei, "  Sommer 88.\n\nZweiter Absatz.  ", dt.date(2026, 12, 19))
    sf = StoryFile.load(ordner / "geschichte.md")
    assert sf.abschrift_text(datei) == "Sommer 88.\n\nZweiter Absatz."
    assert sf.aufnahme(datei)["korrigiert"] == "2026-12-19"
    assert f"[Aufnahme anhören]({datei})" in sf.body and "## Anna erzählt" in sf.body
    with pytest.raises(KeyError):
        a.edit_transcript(ordner, "gibtsnicht.webm", "x")


def test_fotos(tmp_path):
    a = Archive(tmp_path / "archiv")
    ordner = a.create_story("anna", "Hollandfahrt", "1998-07")
    datei = a.add_recording(ordner, _wav(tmp_path), "audio/webm", "anna", "Anna")
    a.set_transcript(ordner, datei, SEG)
    bild = tmp_path / "x.jpg"
    bild.write_bytes(b"JPEGDATEN")
    f1 = a.add_photo(ordner, bild, "image/jpeg", "Thomas [links] am Strand", "1998:07:12", "IMG_001.JPG", dt.date(2026, 12, 19))
    bild.write_bytes(b"PNG")
    f2 = a.add_photo(ordner, bild, "image/png", heute=dt.date(2026, 12, 19))
    assert (f1, f2) == ("foto-2026-12-19.jpg", "foto-2026-12-19-2.png")
    assert (ordner / f1).read_bytes() == b"JPEGDATEN"
    sf = StoryFile.load(ordner / "geschichte.md")
    assert [f["datei"] for f in sf.meta["fotos"]] == [f1, f2]
    assert sf.meta["fotos"][0]["original"] == "IMG_001.JPG"
    assert "![Thomas (links) am Strand](foto-2026-12-19.jpg)\n*Thomas [links] am Strand*" in sf.body
    assert sf.body.index("## Fotos") < sf.body.index("## Anna erzählt")
    assert sf.abschrift_text(datei).startswith("Das war im Sommer 98.")

    a.update_photo(ordner, f2, "Das Zelt")
    assert "![Das Zelt](foto-2026-12-19-2.png)" in StoryFile.load(ordner / "geschichte.md").body
    with pytest.raises(ValueError):
        a.add_photo(ordner, _wav(tmp_path), "audio/webm")

    # Fotos ziehen beim Umbenennen mit um; Entfernen legt in den Papierkorb
    ordner = a.update_meta(ordner, "anna", titel="Holland 98")
    assert (ordner / f1).exists()
    korb = a.remove_photo(ordner, "anna", f1)
    assert korb.read_bytes() == b"JPEGDATEN" and korb.parent.name == "papierkorb"
    a.remove_photo(ordner, "anna", f2)
    sf = StoryFile.load(ordner / "geschichte.md")
    assert "fotos" not in sf.meta and "## Fotos" not in sf.body and "\n\n\n" not in sf.body
    with pytest.raises(KeyError):
        a.remove_photo(ordner, "anna", f2)
    assert len(list(a.iter_stories())) == 1


def test_personen_und_orte_in_geschichte(tmp_path):
    a = Archive(tmp_path / "archiv")
    ordner = a.create_story("anna", "Holland", "1998-07")
    a.set_auto_verzeichnis(ordner, ["Thomas", "thomas", " Herbert "], ["Zandvoort"], dt.date(2026, 12, 19))
    sf = StoryFile.load(ordner / "geschichte.md")
    assert (sf.meta["personen"], sf.meta["orte"], sf.meta["ki_personen"]) == (["Thomas", "Herbert"], ["Zandvoort"], "2026-12-19")

    # Von Hand entfernt: kommt bei der nächsten KI-Runde nicht wieder
    ordner = a.update_meta(ordner, "anna", personen=["Thomas", "Papa"])
    a.set_auto_verzeichnis(ordner, ["Herbert", "Klaus"], ["Zandvoort", "Amsterdam"])
    sf = StoryFile.load(ordner / "geschichte.md")
    assert sf.meta["personen"] == ["Thomas", "Papa", "Klaus"]
    assert sf.meta["orte"] == ["Zandvoort", "Amsterdam"]
    assert sf.meta["ki_verworfen"] == {"personen": ["Herbert"]}
    # ... außer man trägt es selbst wieder ein
    ordner = a.update_meta(ordner, "anna", personen=["Herbert"])
    sf = StoryFile.load(ordner / "geschichte.md")
    assert sf.meta["ki_verworfen"] == {"personen": ["Thomas", "Papa", "Klaus"]}

    # Neue Aufnahme: KI schaut noch einmal
    a.add_recording(ordner, _wav(tmp_path), "audio/webm", "anna", "Anna")
    assert "ki_personen" not in StoryFile.load(ordner / "geschichte.md").meta


def test_verzeichnis(tmp_path):
    a = Archive(tmp_path / "archiv")
    v = a.verzeichnis
    assert v.alle("anna", "personen") == []
    e = v.speichern("anna", "personen", "Mama", dict(beziehung="Mutter", notiz="Hat gern gebacken.", auch=["Mutti"]))
    assert e["name"] == "Mama" and e["datei"] == "mama.md"
    # Umbenennen: alter Name bleibt als anderer Name
    e = v.speichern("anna", "personen", "Mutti", dict(name="Erika Müller"))
    assert (e["name"], e["auch"], e["beziehung"], e["notiz"]) == ("Erika Müller", ["Mutti", "Mama"], "Mutter", "Hat gern gebacken.")
    pfad = tmp_path / "archiv/anna/personen/erika-mueller.md"
    assert pfad.exists() and not (tmp_path / "archiv/anna/personen/mama.md").exists()
    assert "# Erika Müller\n\nHat gern gebacken." in pfad.read_text()
    assert v.zuordnung("anna", "personen") == {"erika müller": "Erika Müller", "mutti": "Erika Müller", "mama": "Erika Müller"}

    v.speichern("anna", "personen", "Thomas", dict(notiz="Schulfreund"))
    with pytest.raises(ValueError):
        v.speichern("anna", "personen", "Thomas", dict(name="Mama"))
    e = v.zusammenfuehren("anna", "personen", "Tommy", "Thomas")
    assert e["auch"] == ["Tommy"]
    e = v.zusammenfuehren("anna", "personen", "Thomas", "Erika Müller", dt.date(2026, 12, 19))
    assert e["auch"] == ["Mutti", "Mama", "Thomas", "Tommy"] and e["notiz"] == "Hat gern gebacken.\n\nSchulfreund"
    assert (tmp_path / "archiv/anna/papierkorb/personen_2026-12-19_thomas.md").exists()
    assert [x["name"] for x in v.alle("anna", "personen")] == ["Erika Müller"]
    with pytest.raises(ValueError):
        v.alle("anna", "katzen")
    # Verzeichnisse sind keine Geschichten
    assert list(a.iter_stories()) == []


def test_namensliste(tmp_path):
    a = Archive(tmp_path)
    assert a.read_names("anna") == []
    assert a.write_names("anna", ["Müller, Erika", "  Mia  ", "müller", "", "# kein Name"]) == [
        "Müller",
        "Erika",
        "Mia",
    ]
    text = (tmp_path / "anna/namen.txt").read_text()
    assert text.startswith("# ") and text.endswith("Mia\n")
    (tmp_path / "anna/namen.txt").write_text(text + "Mia\n")
    assert a.read_names("anna")[-1] == "Mia"
    assert list(a.iter_stories()) == []


def test_whisper_hinweis():
    assert whisper_hinweis("Hollandfahrt", "Erster Urlaub?", ["Müller", "Mia"]) == (
        "Hollandfahrt. Erster Urlaub? Namen: Müller, Mia."
    )
    assert whisper_hinweis("Erster Urlaub?", "Erster Urlaub?", []) == "Erster Urlaub?"
    assert whisper_hinweis(None, None, []) == ""


def test_zweite_aufnahme_gleicher_tag(tmp_path):
    a = Archive(tmp_path)
    ordner = a.create_story("anna", "Test")
    d1 = a.add_recording(ordner, _wav(tmp_path, "a"), "video/mp4", "anna", "Anna", dt.date(2026, 1, 1))
    d2 = a.add_recording(ordner, _wav(tmp_path, "b"), "video/mp4", "anna", "Anna", dt.date(2026, 1, 1))
    assert (d1, d2) == ("2026-01-01_anna.mp4", "2026-01-01_anna-2.mp4")
    assert StoryFile.load(ordner / "geschichte.md").aufnahme(d2)["typ"] == "video"


def test_umzug_bei_neuem_datum_und_titel(tmp_path):
    a = Archive(tmp_path)
    ordner = a.create_story("anna", "Erstes Auto")
    assert ordner.parent.name == "ohne-datum"
    neu = a.update_meta(ordner, "anna", passiert="1999", titel="Mein erstes Auto")
    assert neu == tmp_path / "anna/geschichten/1999/1999_mein-erstes-auto"
    assert not (tmp_path / "anna/geschichten/ohne-datum").exists()
    sf = StoryFile.load(neu / "geschichte.md")
    assert sf.meta["titel"] == "Mein erstes Auto"
    assert sf.body.startswith("# Mein erstes Auto")


def test_passiert_wird_geprueft(tmp_path):
    with pytest.raises(ValueError):
        Archive(tmp_path).create_story("anna", "X", "Sommer 98")


def test_von_hand_angelegt_bekommt_id(tmp_path):
    a = Archive(tmp_path)
    d = tmp_path / "anna/geschichten/2001/2001_hand"
    d.mkdir(parents=True)
    (d / "geschichte.md").write_text("---\ntitel: Hand\npassiert: 2001\n---\n\n# Hand\n")
    [(user, ordner, sf)] = list(a.iter_stories())
    assert user == "anna" and ordner == d
    sf = a.ensure_id(ordner, sf)
    assert StoryFile.load(d / "geschichte.md").meta["id"] == sf.meta["id"]
