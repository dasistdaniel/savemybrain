"""Startet den Abschreib-Dienst.

Umgebungsvariablen:
    SMB_URL               Adresse des Servers, z. B. http://app:8000 oder https://erinnerungen.example.de
    SMB_WORKER_TOKEN      dasselbe Token wie auf dem Server. Leer: aus SMB_WORKER_TOKEN_DATEI lesen
    SMB_WORKER_TOKEN_DATEI  Standard /daten/worker-token (legt der Server beim ersten Start an)
    SMB_ABFRAGE           Sekunden zwischen zwei Abfragen (Standard 120)
    SMB_ENTLADEN_NACH     Sekunden ohne Arbeit, bis das Modell den Speicher freigibt (Standard 300)

  Abschrift, lokal (Standard):
    SMB_WHISPER_MODELL    Standard: large-v3-turbo
    SMB_GERAET            auto (Standard), cuda oder cpu
    SMB_RECHENART         auto (Standard: int8_float16 auf der Grafikkarte, int8 auf der CPU)
  Abschrift über eine OpenAI-kompatible Schnittstelle (speaches, OpenAI, Groq, …):
    SMB_ABSCHRIFT_URL     Basisadresse mit /v1, z. B. https://api.openai.com/v1
    SMB_ABSCHRIFT_MODELL  z. B. whisper-1 (OpenAI), whisper-large-v3-turbo (Groq)
    SMB_ABSCHRIFT_SCHLUESSEL  API-Schlüssel, falls nötig

  Sprachmodell für Kategorien, Personen/Orte und Nachfragen:
    SMB_TAGS              auto (Standard): sobald das Sprachmodell erreichbar ist; 1 = immer, 0 = nie
    SMB_OLLAMA            Ollama-Adresse (Standard http://localhost:11434)
    SMB_TAG_MODELL        Modell in Ollama (Standard qwen3:8b), wird bei Bedarf heruntergeladen
  … oder über eine OpenAI-kompatible Schnittstelle (LM Studio, vLLM, OpenAI, Mistral, …):
    SMB_KI_URL            Basisadresse mit /v1, z. B. http://192.168.1.10:1234/v1
    SMB_KI_MODELL         Modellname beim Anbieter
    SMB_KI_SCHLUESSEL     API-Schlüssel, falls nötig
    SMB_KI_EXTRA          zusätzliche Felder als JSON, z. B. {"reasoning_effort": "low"}
"""

import json
import logging
import os
import time
from pathlib import Path

import httpx

from .core import OllamaTagger, OpenAITagger, OpenAITranscriber, WhisperTranscriber, ein_auftrag

log = logging.getLogger("smb_worker")


def token_holen(warten: float = 2) -> str:
    """Token aus der Umgebung oder aus der Datei, die der Server anlegt (beim ersten Start abwarten)."""
    if token := os.environ.get("SMB_WORKER_TOKEN", "").strip():
        return token
    datei = Path(os.environ.get("SMB_WORKER_TOKEN_DATEI", "/daten/worker-token"))
    gemeldet = False
    while True:
        try:
            if token := datei.read_text().strip():
                return token
        except OSError:
            pass
        if not gemeldet:
            log.info("Warte auf das Token in %s (legt der Server beim ersten Start an)", datei)
            gemeldet = True
        time.sleep(warten)


def transcriber_aus_umgebung():
    if url := os.environ.get("SMB_ABSCHRIFT_URL", "").strip():
        return OpenAITranscriber(
            url=url,
            modell=os.environ.get("SMB_ABSCHRIFT_MODELL", "whisper-1"),
            schluessel=os.environ.get("SMB_ABSCHRIFT_SCHLUESSEL", ""),
        )
    return WhisperTranscriber(
        modell=os.environ.get("SMB_WHISPER_MODELL", "large-v3-turbo"),
        geraet=os.environ.get("SMB_GERAET", "auto"),
        rechenart=os.environ.get("SMB_RECHENART", "auto"),
    )


def tagger_aus_umgebung():
    if os.environ.get("SMB_TAGS", "auto") not in ("1", "auto"):
        return None
    if url := os.environ.get("SMB_KI_URL", "").strip():
        return OpenAITagger(
            url=url,
            modell=os.environ.get("SMB_KI_MODELL", ""),
            schluessel=os.environ.get("SMB_KI_SCHLUESSEL", ""),
            extra=json.loads(os.environ.get("SMB_KI_EXTRA") or "{}"),
        )
    return OllamaTagger(
        url=os.environ.get("SMB_OLLAMA", "http://localhost:11434"),
        modell=os.environ.get("SMB_TAG_MODELL", "qwen3:8b"),
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    url = os.environ["SMB_URL"].rstrip("/")
    token = token_holen()
    abfrage = int(os.environ.get("SMB_ABFRAGE", "120"))
    entladen_nach = int(os.environ.get("SMB_ENTLADEN_NACH", "300"))
    tags = os.environ.get("SMB_TAGS", "auto")
    transcriber = transcriber_aus_umgebung()
    tagger = tagger_aus_umgebung()
    anbieter = {"abschrift": transcriber.beschreibung(), "ki": tagger.beschreibung() if tagger else None}
    log.info("Abschrift: %s", anbieter["abschrift"])
    log.info("Sprachmodell: %s", anbieter["ki"] or "aus")
    for teil in anbieter.values():
        if teil and teil.get("extern"):
            log.warning("%s liegt außer Haus: Geschichten werden dorthin geschickt", teil.get("host"))
    client = httpx.Client(
        base_url=url,
        # Für die Anzeige in der App (Einstellungen → KI und Datenschutz)
        headers={"Authorization": f"Bearer {token}", "X-SMB-Anbieter": json.dumps(anbieter)},
        timeout=httpx.Timeout(60, read=600),
    )
    log.info("Abschreib-Dienst läuft, Server: %s", url)
    zuletzt_gearbeitet = time.monotonic()
    einmal = os.environ.get("SMB_EINMAL") == "1"
    while True:
        # Bei "auto" nur mit Sprachmodell-Aufträgen, wenn es wirklich erreichbar ist
        aktiv = tagger if tags == "1" or (tagger and tagger.bereit()) else None
        try:
            gearbeitet = ein_auftrag(client, transcriber, aktiv)
        except httpx.HTTPError as e:
            log.warning("Server nicht erreichbar: %s", e)
            gearbeitet = False
        if gearbeitet:
            zuletzt_gearbeitet = time.monotonic()
            continue
        if einmal:
            break
        if time.monotonic() - zuletzt_gearbeitet > entladen_nach:
            transcriber.unload()
        time.sleep(abfrage)


if __name__ == "__main__":
    main()
