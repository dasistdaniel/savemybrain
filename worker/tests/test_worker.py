"""Der Dienst gegen einen echten Server (im Test), mit einer Ersatz-Abschrift."""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "server/tests"))

from conftest import PASSWORT, TOKEN, client, hochladen, settings  # noqa: E402,F401

from smb_worker.core import ein_auftrag  # noqa: E402


class Ersatz:
    def __init__(self):
        self.hinweise = []

    def transcribe(self, wav, hinweis):
        assert wav.read_bytes()[:4] == b"RIFF"
        self.hinweise.append(hinweis)
        return "de", [{"start": 0.0, "end": 1.0, "text": "Hallo Kinder."}]

    entladen = 0

    def unload(self):
        self.entladen += 1


def test_auftrag_abarbeiten(client, tmp_path):
    client.post("/api/anmelden", json={"passwort": PASSWORT})
    ton = tmp_path / "ton.webm"
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:a", "libopus", str(ton)],
        check=True,
    )
    uid = hochladen(client, ton.read_bytes(), stueck=1024)
    g = client.post("/api/geschichten", json={"upload_id": uid, "titel": "Ein Ton", "frage": "Was hörst du?"}).json()

    client.headers["Authorization"] = f"Bearer {TOKEN}"
    ersatz = Ersatz()
    assert ein_auftrag(client, ersatz) is True
    assert ein_auftrag(client, ersatz) is False
    assert ersatz.hinweise == ["Ein Ton. Was hörst du?"]

    a = client.get(f"/api/geschichten/{g['id']}").json()["aufnahmen"][0]
    assert a["abschrift"] == "fertig" and a["text"] == "Hallo Kinder."

    # Mit Sprachmodell: danach die Einordnung
    tagger = ErsatzTagger()
    assert ein_auftrag(client, ersatz, tagger) is True  # Tags
    assert ein_auftrag(client, ersatz, tagger) is True  # Personen und Orte
    assert ein_auftrag(client, ersatz, tagger) is True  # Nachfragen
    assert ein_auftrag(client, ersatz, tagger) is False
    assert tagger.texte == ["Hallo Kinder."] * 3 and ersatz.entladen == 3
    g = client.get(f"/api/geschichten/{g['id']}").json()
    assert g["tags"] == ["Kinder", "Musik"]
    assert (g["personen"], g["orte"]) == (["Mutter"], ["Hamburg"])
    assert [n["text"] for n in g["nachfragen"]] == ["Welches Lied war das?"]


class ErsatzTagger:
    def __init__(self):
        self.texte = []

    def einordnen(self, auftrag):
        self.texte.append(auftrag["text"])
        return "Gibt es nicht", ["Kinder", "Musik"]

    def nachfragen(self, auftrag):
        self.texte.append(auftrag["text"])
        return False, ["Welches Lied war das?"]

    def erfassen(self, auftrag):
        self.texte.append(auftrag["text"])
        assert auftrag["erzaehler"]
        return ["Mutter"], ["Hamburg"]


def test_erfassen_filtert_ausgedachtes(monkeypatch):
    from smb_worker.core import OllamaTagger

    t = OllamaTagger()
    antwort = {"personen": ["Erika", "Anna", "Mutter", "Klaus-Peter", "Onkel Heinz"], "orte": ["Hamburg", "Paris"]}
    monkeypatch.setattr(t, "_frage_modell", lambda *a: antwort)
    a = {"erzaehler": "Anna", "text": "Mit Rika, äh Erika, und Mama und Heinz waren wir in Hamburg.",
         "personen_bekannt": ["Erika (auch: Rika)"]}
    assert t.erfassen(a) == (["Erika", "Mutter", "Onkel Heinz"], ["Hamburg"])
    p = t.erfassen_prompt(a)
    assert "außer Anna selbst" in p and "Erika (auch: Rika)" in p
    # Ein erfundener Verwandter ohne passendes Wort im Text fliegt raus
    antwort["personen"] = ["Vater", "Oma", "Mutter"]
    assert t.erfassen(a)[0] == ["Mutter"]


def test_phantome_entfernen():
    from smb_worker.core import phantome_entfernen

    seg = [
        {"start": 0, "end": 5, "text": "Opa Werner war Schreiner. Untertitelung des ZDF, 2020"},
        {"start": 37, "end": 67, "text": "Untertitelung des ZDF, 2020"},
        {"start": 70, "end": 72, "text": "Untertitel im Auftrag des ZDF für funk, 2017"},
        {"start": 73, "end": 75, "text": "Vielen Dank fürs Zuschauen!"},
        {"start": 80, "end": 82, "text": "Wir haben im ZDF Wetten dass geschaut. Vielen Dank, Mama."},
    ]
    assert [s["text"] for s in phantome_entfernen(seg)] == [
        "Opa Werner war Schreiner.",
        "Wir haben im ZDF Wetten dass geschaut. Vielen Dank, Mama.",
    ]


def test_ollama_prompt():
    from smb_worker.core import OllamaTagger

    p = OllamaTagger().prompt(
        {"kategorien": ["Kindheit", "Schule"], "tags_bekannt": ["Opa"], "titel": "Garten", "frage": None, "text": "Wir..."}
    )
    assert "Kindheit, Schule" in p and "Opa" in p and "Wir..." in p and "Beantwortete Frage" not in p

    t = OllamaTagger()
    a = {"titel": "Date", "text": "Klaus fuhr.", "bisherige": ["Wer war Klaus?"], "sensibel_pruefen": False}
    p = t.nachfragen_prompt(a)
    assert "Wer war Klaus?" in p and "Klaus fuhr." in p and "Du-Form" in p


def test_belastende_fragen_werden_nie_gestellt():
    from smb_worker.core import BELASTEND

    assert BELASTEND.search("Wie habt ihr den Hund begraben?")
    assert BELASTEND.search("Wie war es, als Opa gestorben ist?")
    assert not BELASTEND.search("Wer war Onkel Heinz?")
    assert not BELASTEND.search("Was hast du am Baggersee gefangen?")


def test_kaputte_datei_meldet_fehler(client):
    client.post("/api/anmelden", json={"passwort": PASSWORT})
    uid = hochladen(client, b"kein audio")
    g = client.post("/api/geschichten", json={"upload_id": uid, "titel": "Kaputt"}).json()
    client.headers["Authorization"] = f"Bearer {TOKEN}"
    assert ein_auftrag(client, Ersatz()) is True
    a = client.get(f"/api/geschichten/{g['id']}").json()["aufnahmen"][0]
    assert a["abschrift"] == "offen"  # erst nach 3 Versuchen endgültig


def test_nachfragen_werden_geglaettet():
    from smb_worker.core import glaetten

    assert glaetten("Wer war dieser Jens – war das ein guter Kumpel von dir?") == "Wer war dieser Jens?"
    assert glaetten("Wie sah dein **Commodore 64** aus?") == "Wie sah dein Commodore 64 aus?"
    assert glaetten("Wer war Holger? Und was hat er gemacht?") == "Wer war Holger?"
    assert glaetten("Wie war die DJ-Erfahrung?") == "Wie war die DJ-Erfahrung?"
    assert glaetten("  ") == ""
    assert glaetten("Wie hast du Holger kennengelernt, und was hat er beigetragen?") == "Wie hast du Holger kennengelernt?"
    assert glaetten("Wie sah Klaus aus und was hat er gearbeitet?") == "Wie sah Klaus aus?"
    # „und“ ohne zweite Frage bleibt stehen
    assert glaetten("Wer war bei dir und Holger dabei?") == "Wer war bei dir und Holger dabei?"


def test_ollama_bereit_laedt_fehlendes_modell(monkeypatch):
    import httpx

    from smb_worker import core

    aufrufe = []

    def antwort(request):
        aufrufe.append(request.url.path)
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "anderes:1b"}]})
        return httpx.Response(200, json={"status": "success"})

    transport = httpx.MockTransport(antwort)
    monkeypatch.setattr(core.httpx, "get", lambda url, **kw: httpx.Client(transport=transport).get(url))
    monkeypatch.setattr(core.httpx, "post", lambda url, **kw: httpx.Client(transport=transport).post(url, json=kw.get("json")))
    t = core.OllamaTagger(url="http://ollama:11434", modell="qwen3:8b")
    assert t.bereit(jetzt=1000) is True
    assert aufrufe == ["/api/tags", "/api/pull"]
    # Innerhalb von 10 Minuten nicht noch einmal nachsehen
    assert t.bereit(jetzt=1100) is True and len(aufrufe) == 2


def test_ollama_nicht_erreichbar(monkeypatch):
    import httpx

    from smb_worker import core

    def weg(url, **kw):
        raise httpx.ConnectError("weg")

    monkeypatch.setattr(core.httpx, "get", weg)
    assert core.OllamaTagger(url="http://ollama:11434").bereit(jetzt=1000) is False


def test_cpu_ohne_grafikkarte(monkeypatch):
    from smb_worker import core

    monkeypatch.setattr(core, "grafikkarte_da", lambda: False)
    w = core.WhisperTranscriber(geraet="auto", rechenart="auto")
    assert (w.geraet, w.rechenart) == ("cpu", "int8")


def test_token_aus_datei(tmp_path, monkeypatch):
    from smb_worker.__main__ import token_holen

    monkeypatch.delenv("SMB_WORKER_TOKEN", raising=False)
    (tmp_path / "worker-token").write_text("abc\n")
    monkeypatch.setenv("SMB_WORKER_TOKEN_DATEI", str(tmp_path / "worker-token"))
    assert token_holen() == "abc"


def test_prompt_passt_zur_rolle():
    from smb_worker.core import OllamaTagger, system_nachfragen

    assert "Eine Oma" in system_nachfragen("Oma", "Enkel") and "die Enkel" in system_nachfragen("Oma", "Enkel")
    assert "Ein Mensch" in system_nachfragen("", "Familie")
    assert "Vater" not in system_nachfragen("", "Kinder")
    t = OllamaTagger()
    assert "„deine Mutter“" in t.nachfragen_prompt({"erzaehler": "Anna", "text": "x", "publikum": "Kinder"})
    assert "„deine Mutter“" not in t.nachfragen_prompt({"erzaehler": "Anna", "text": "x", "publikum": "Enkel"})
