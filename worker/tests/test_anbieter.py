"""OpenAI-kompatible Anbieter und die Regeln für fremde Dienste."""

import json
import wave

import httpx
import pytest

from smb_worker import core


@pytest.mark.parametrize(
    "url, extern",
    [
        ("http://localhost:11434", False),
        ("http://ollama:11434", False),
        ("http://192.168.1.10:1234/v1", False),
        ("http://100.101.102.103:8000/v1", False),
        ("http://spiele-pc.tail1234.ts.net:11434", False),
        ("http://nas.fritz.box:8000/v1", False),
        ("https://api.openai.com/v1", True),
        ("https://api.mistral.ai/v1", True),
        ("http://8.8.8.8/v1", True),
    ],
)
def test_ist_extern(url, extern):
    assert core.ist_extern(url) is extern


def stille(pfad):
    with wave.open(str(pfad), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\0\0" * 16000)


def test_openai_abschrift(tmp_path, monkeypatch):
    gesendet = []

    def post(url, headers=None, data=None, files=None, timeout=None):
        gesendet.append((url, headers, dict(data), files["file"][0]))
        if data.get("response_format") == "verbose_json":
            return httpx.Response(400, json={"error": "kenn ich nicht"}, request=httpx.Request("POST", url))
        return httpx.Response(200, json={"text": " Hallo Kinder. ", "language": "german", "duration": 1.0},
                              request=httpx.Request("POST", url))

    monkeypatch.setattr(core.httpx, "post", post)
    stille(tmp_path / "ton.wav")
    t = core.OpenAITranscriber("https://api.example.com/v1", modell="whisper-1", schluessel="sk-test")
    sprache, segmente = t.transcribe(tmp_path / "ton.wav", "Münster")
    assert sprache == "de" and segmente == [{"start": 0.0, "end": 1.0, "text": "Hallo Kinder."}]
    url, kopf, felder, datei = gesendet[0]
    assert url == "https://api.example.com/v1/audio/transcriptions" and kopf == {"Authorization": "Bearer sk-test"}
    assert felder["prompt"] == "Münster" and felder["language"] == "de" and datei == "ton.mp3"
    # Rückfall ohne Zeitmarken
    assert gesendet[1][2]["response_format"] == "json"
    assert t.beschreibung() == {"art": "openai", "host": "api.example.com", "modell": "whisper-1", "extern": True}


def test_openai_sprachmodell_faellt_auf_json_object_zurueck(monkeypatch):
    formate = []

    def post(url, headers=None, json=None, timeout=None):
        formate.append(json["response_format"]["type"])
        if json["response_format"]["type"] == "json_schema":
            return httpx.Response(400, request=httpx.Request("POST", url))
        inhalt = '```json\n{"kategorie": "Kindheit", "tags": ["Münster"]}\n```'
        return httpx.Response(200, json={"choices": [{"message": {"content": inhalt}}]}, request=httpx.Request("POST", url))

    monkeypatch.setattr(core.httpx, "post", post)
    t = core.OpenAITagger("http://192.168.1.10:1234/v1", modell="qwen3-8b")
    kategorie, tags = t.einordnen({"kategorien": ["Kindheit"], "titel": "x", "text": "In Münster …"})
    assert (kategorie, tags) == ("Kindheit", ["Münster"]) and formate == ["json_schema", "json_object"]
    # Danach gleich json_object, ohne erneuten Fehlversuch
    t.einordnen({"kategorien": ["Kindheit"], "titel": "x", "text": "In Münster …"})
    assert formate == ["json_schema", "json_object", "json_object"] and t.extern is False


@pytest.mark.parametrize("feld", [dict(nur_zuhause=True), dict(nachfragen_modus="aus")])
def test_private_geschichte_geht_nicht_hinaus(feld):
    class Fremd:
        extern = True
        url = "https://api.example.com/v1"

        def einordnen(self, a):
            raise AssertionError("darf nicht aufgerufen werden")

    class Ersatz:
        def unload(self):
            pass

    ergebnisse = []

    def antwort(request):
        if request.url.path == "/api/worker/auftrag":
            return httpx.Response(200, json={"id": 7, "art": "tags", "text": "Geheim"} | feld)
        ergebnisse.append(json.loads(request.content))
        return httpx.Response(200, json={"ok": True})

    client = httpx.Client(base_url="http://app", transport=httpx.MockTransport(antwort))
    assert core.ein_auftrag(client, Ersatz(), Fremd()) is True
    assert ergebnisse == [{}]
