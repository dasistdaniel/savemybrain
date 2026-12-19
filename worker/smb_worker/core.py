"""Ein Durchlauf: Auftrag holen, Ton herausziehen, abschreiben, Ergebnis zurückschicken."""

from __future__ import annotations

import gc
import logging
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Protocol

import httpx

log = logging.getLogger("smb_worker")


# Sätze, die Whisper in Stille oder Rauschen erfindet. Es hat viele Untertitel von
# Fernsehsendern und YouTube gelernt, daher stammen diese Abspänne.
PHANTOME = [
    re.compile(p, re.I)
    for p in (
        r"untertitel\w*\b.{0,40}\b(zdf|ard|wdr|swr|ndr|mdr|br|hr|rbb|sr|funk|phoenix|arte|3sat)\b",
        r"untertitel\w* im auftrag",
        r"untertitel\w* (von|durch) .{0,40}(community|amara)",
        r"amara\.org",
        r"(copyright|©)\s.{0,30}\b(zdf|ard|wdr|swr|ndr|mdr|br)\b",
        r"vielen dank (fürs|für's|für das|für ihr) zu(schauen|sehen|hören)",
        r"danke (fürs|für's) zu(schauen|sehen|hören)",
        r"\b(abonniert?|abonnieren)\b.{0,30}\bkanal\b",
        r"bis zum nächsten (mal|video)\b.{0,20}(tschüss|ciao)",
    )
]


def phantome_entfernen(segmente: list[dict]) -> list[dict]:
    """Wirft erfundene Abspann-Sätze heraus; der Rest eines Segments bleibt."""
    sauber = []
    for s in segmente:
        saetze = re.split(r"(?<=[.!?])\s+", s["text"])
        behalten = [x for x in saetze if not any(p.search(x) for p in PHANTOME)]
        if len(behalten) != len(saetze):
            log.info("Erfundener Satz entfernt: %r", " ".join(x for x in saetze if x not in behalten))
        text = " ".join(behalten).strip()
        if text:
            sauber.append({**s, "text": text})
    return sauber


class Transcriber(Protocol):
    def transcribe(self, wav: Path, hinweis: str) -> tuple[str | None, list[dict]]: ...

    def unload(self) -> None: ...


def grafikkarte_da() -> bool:
    """Gibt es eine NVIDIA-Grafikkarte, die faster-whisper nutzen kann?"""
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


class WhisperTranscriber:
    """faster-whisper auf der Grafikkarte. Das Modell wird erst bei Bedarf geladen
    und nach einer Pause wieder entladen, damit die Grafikkarte frei für Spiele ist."""

    def __init__(self, modell: str = "large-v3-turbo", geraet: str = "cuda", rechenart: str = "int8_float16",
                 sprache: str | None = "de"):
        self.modell_name = modell
        self.geraet = geraet
        self.rechenart = rechenart
        if geraet == "auto":
            self.geraet = "cuda" if grafikkarte_da() else "cpu"
        if rechenart == "auto":
            # int8_float16 geht nur auf der Grafikkarte
            self.rechenart = "int8_float16" if self.geraet == "cuda" else "int8"
        self.sprache = sprache
        self.modell = None
        self.extern = False

    def beschreibung(self) -> dict:
        return {"art": "lokal", "modell": self.modell_name, "geraet": self.geraet, "extern": False}

    def _laden(self):
        if self.modell is None:
            from faster_whisper import WhisperModel

            log.info("Lade Whisper-Modell %s auf %s (%s)", self.modell_name, self.geraet, self.rechenart)
            self.modell = WhisperModel(self.modell_name, device=self.geraet, compute_type=self.rechenart)
        return self.modell

    def transcribe(self, wav: Path, hinweis: str) -> tuple[str | None, list[dict]]:
        import wave

        import numpy as np

        modell = self._laden()
        # Selbst einlesen statt über PyAV: ffmpeg hat schon 16 kHz mono PCM erzeugt
        with wave.open(str(wav), "rb") as w:
            ton = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        segmente, info = modell.transcribe(
            ton,
            language=self.sprache,
            initial_prompt=hinweis or None,
            vad_filter=True,
            beam_size=5,
            condition_on_previous_text=False,
            # Längere Stille überspringen statt dort etwas zu erfinden
            word_timestamps=True,
            hallucination_silence_threshold=2.0,
        )
        ergebnis = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segmente]
        return info.language, phantome_entfernen(ergebnis)

    def unload(self) -> None:
        if self.modell is not None:
            log.info("Entlade Whisper-Modell")
            self.modell = None
            gc.collect()


def ist_extern(url: str) -> bool:
    """Verlässt eine Anfrage an diese Adresse das eigene Netz?

    Zu Hause gelten: localhost, private und Tailscale-Adressen, Namen ohne Punkt (Docker-Dienste
    wie „ollama“) und typische Heimnetz-Endungen. Alles andere ist ein fremder Dienst.
    """
    import ipaddress
    from urllib.parse import urlparse

    host = (urlparse(url).hostname or "").lower()
    if not host or "." not in host:
        return False
    if host.endswith((".local", ".lan", ".home", ".internal", ".localhost", ".ts.net", ".fritz.box")):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return True
    return not (ip.is_private or ip.is_loopback or ip in ipaddress.ip_network("100.64.0.0/10"))


def kopf_mit_schluessel(schluessel: str) -> dict:
    return {"Authorization": f"Bearer {schluessel}"} if schluessel else {}


# OpenAI liefert die Sprache ausgeschrieben, Whisper lokal als Kürzel
SPRACHEN = {"german": "de", "english": "en", "deutsch": "de"}


class OpenAITranscriber:
    """Abschrift über eine OpenAI-kompatible Schnittstelle (/v1/audio/transcriptions).

    Passt zu lokalen Servern wie speaches oder faster-whisper-server, aber auch zu OpenAI und Groq.
    Der Ton geht als MP3 mit 32 kbit/s hinaus (~14 MB pro Stunde): viele Dienste nehmen höchstens 25 MB.
    """

    def __init__(self, url: str, modell: str = "whisper-1", schluessel: str = "", sprache: str | None = "de"):
        self.url = url.rstrip("/")
        self.modell_name = modell
        self.schluessel = schluessel
        self.sprache = sprache
        self.extern = ist_extern(url)

    def beschreibung(self) -> dict:
        from urllib.parse import urlparse

        return {"art": "openai", "host": urlparse(self.url).hostname, "modell": self.modell_name, "extern": self.extern}

    def transcribe(self, wav: Path, hinweis: str) -> tuple[str | None, list[dict]]:
        mp3 = wav.with_suffix(".mp3")
        subprocess.run(
            ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(wav),
             "-ac", "1", "-b:a", "32k", str(mp3)],
            check=True, capture_output=True,
        )
        felder = {"model": self.modell_name, "response_format": "verbose_json",
                  "timestamp_granularities[]": "segment"}
        if self.sprache:
            felder["language"] = self.sprache
        if hinweis:
            felder["prompt"] = hinweis
        r = self._senden(mp3, felder)
        if r.status_code in (400, 422):
            # Manche Server kennen kein verbose_json: dann ohne Zeitmarken
            felder = {k: v for k, v in felder.items() if k not in ("response_format", "timestamp_granularities[]")}
            felder["response_format"] = "json"
            r = self._senden(mp3, felder)
        r.raise_for_status()
        j = r.json()
        segmente = j.get("segments") or [{"start": 0.0, "end": float(j.get("duration") or 0), "text": j.get("text", "")}]
        ergebnis = [
            {"start": round(float(s.get("start", 0)), 2), "end": round(float(s.get("end", 0)), 2), "text": s["text"].strip()}
            for s in segmente
            if str(s.get("text", "")).strip()
        ]
        sprache = str(j.get("language") or self.sprache or "").lower()
        return SPRACHEN.get(sprache, sprache[:2] or None), phantome_entfernen(ergebnis)

    def _senden(self, datei: Path, felder: dict) -> httpx.Response:
        with datei.open("rb") as f:
            return httpx.post(
                f"{self.url}/audio/transcriptions",
                headers=kopf_mit_schluessel(self.schluessel),
                data=felder,
                files={"file": (datei.name, f, "audio/mpeg")},
                timeout=httpx.Timeout(30, read=1800),
            )

    def unload(self) -> None:
        pass


class Tagger(Protocol):
    def einordnen(self, auftrag: dict) -> tuple[str | None, list[str]]: ...

    def nachfragen(self, auftrag: dict) -> tuple[bool, list[str]]: ...

    def erfassen(self, auftrag: dict) -> tuple[list[str], list[str]]: ...


# Wer erzählt und für wen: kommt aus dem Profil in der App (Einstellungen → Profil)
WER = {"Vater": "Ein Vater", "Mutter": "Eine Mutter", "Opa": "Ein Opa", "Oma": "Eine Oma"}
FUER_WEN = {"Kinder": "die eigenen Kinder", "Enkel": "die Enkel", "Familie": "die Familie"}


def system_nachfragen(rolle: str = "", publikum: str = "Kinder") -> str:
    """Ohne Pronomen formuliert, damit es für jede Rolle passt."""
    wer = WER.get(rolle, "Ein Mensch")
    fuer = FUER_WEN.get(publikum, "die Familie")
    return (
        f"Du bist ein erfahrener, warmherziger Biograf. {wer} erzählt Geschichten aus dem eigenen Leben, "
        f"damit {fuer} später mehr davon wissen. Nach jeder Geschichte stellst du Nachfragen, "
        "die zum Weitererzählen bringen: neugierig, konkret, wie im echten Gespräch. Antworte nur mit JSON."
    )


SYSTEM_TAGS = (
    "Du ordnest Erinnerungen aus einem privaten Familienarchiv ein. "
    "Ein Mensch erzählt darin Geschichten aus dem eigenen Leben für die Familie. "
    "Antworte nur mit JSON."
)


def glaetten(frage: str) -> str:
    """Eine Nachfrage auf eine einzige, schlichte Frage kürzen.

    Modelle hängen gern nach einem Gedankenstrich oder Fragezeichen eine zweite Frage an
    („Wer war Jens – war das ein Kumpel von dir?“) und setzen Markdown-Sternchen.
    """
    f = " ".join(re.sub(r"[*_`]+", "", frage).split())
    f = re.split(r"\s[–—-]\s", f, maxsplit=1)[0]
    # „Wie hast du Holger kennengelernt, und was hat er …?“ → nur der erste Teil
    f = re.split(r",? und (?=(wie|was|wer|wo|wann|warum|wieso|weshalb|welche[nrms]?|hat|hast|hatte|war|gab)\b)", f, maxsplit=1, flags=re.I)[0]
    if "?" in f:
        f = f[: f.index("?")]
    f = f.rstrip(" ,;:.!")
    return f + "?" if f else ""


# Nachfragen mit diesen Wörtern werden nie gestellt, egal was das Modell meint
BELASTEND = re.compile(
    r"\b(tod|tot|tote[nr]?|sterben|starb|gestorben|verstorben|stirbt|beerdig\w*|begr(a|ä)b\w*|grab|trauer\w*|"
    r"verlust|verloren|abschied\w*|krebs|krankheit|krank|unfall|fehlgeburt|sternenkind\w*|weinen|geweint)\b",
    re.I,
)


# Darf auch ohne genau dieses Wort im Text stehen ("Mama" → Mutter)
VERWANDTE = {
    "mutter": ("mutter", "mama", "mami", "mutti"),
    "vater": ("vater", "papa", "papi", "vati"),
    "oma": ("oma", "omi", "großmutter"),
    "opa": ("opa", "opi", "großvater"),
    "großmutter": ("oma", "omi", "großmutter"),
    "großvater": ("opa", "opi", "großvater"),
    "bruder": ("bruder",),
    "schwester": ("schwester",),
    "onkel": ("onkel",),
    "tante": ("tante",),
}
# Keine einzelnen Personen oder Orte, auch wenn das Modell sie nennt
GRUPPEN = {"kinder", "freunde", "kollegen", "leute", "eltern", "geschwister", "familie", "wir", "man", "alle",
           "nachbarn", "großeltern", "verwandte", "jungs", "mädels"}
ALLGEMEINE_ORTE = {"zuhause", "zu hause", "daheim", "haus", "wohnung", "garten", "schule", "kirche", "arbeit", "büro",
                   "biergarten", "kneipe", "restaurant", "strand", "see", "meer", "wald", "park", "urlaub", "stadt",
                   "dorf", "krankenhaus", "kindergarten", "spielplatz", "keller", "küche", "auto"}


class OllamaTagger:
    """Kategorie und Tags über ein lokales Sprachmodell in Ollama."""

    def __init__(self, url: str = "http://localhost:11434", modell: str = "qwen3:8b"):
        self.url = url.rstrip("/")
        self.modell = modell
        self.extern = ist_extern(url)
        self._geprueft = 0.0
        self._bereit = False

    def beschreibung(self) -> dict:
        from urllib.parse import urlparse

        return {"art": "ollama", "host": urlparse(self.url).hostname, "modell": self.modell, "extern": self.extern}

    def bereit(self, jetzt: float | None = None, abstand: float = 600) -> bool:
        """Ist Ollama erreichbar und das Modell da? Fehlt es, wird es einmal heruntergeladen.

        Das Ergebnis gilt `abstand` Sekunden, damit nicht vor jedem Auftrag gefragt wird.
        So muss niemand etwas einstellen: Läuft Ollama mit, gibt es Tags und Nachfragen, sonst nur Abschriften.
        """
        import time

        jetzt = time.monotonic() if jetzt is None else jetzt
        if self._geprueft and jetzt - self._geprueft < abstand:
            return self._bereit
        self._geprueft = jetzt
        try:
            r = httpx.get(f"{self.url}/api/tags", timeout=10)
            r.raise_for_status()
            namen = {m.get("name") for m in r.json().get("models", [])}
            if self.modell not in namen and f"{self.modell}:latest" not in namen:
                log.info("Lade Sprachmodell %s herunter, das dauert einmalig eine Weile", self.modell)
                httpx.post(
                    f"{self.url}/api/pull", json={"model": self.modell, "stream": False},
                    timeout=httpx.Timeout(30, read=3600),
                ).raise_for_status()
            self._bereit = True
        except httpx.HTTPError as e:
            if self._bereit:
                log.warning("Ollama nicht erreichbar (%s), vorerst nur Abschriften", e)
            self._bereit = False
        return self._bereit

    def prompt(self, a: dict) -> str:
        teile = [f"Kategorien (genau eine wählen oder null): {', '.join(a['kategorien'])}"]
        if a.get("tags_bekannt"):
            teile.append(f"Schon benutzte Tags, bei Bedarf wiederverwenden: {', '.join(a['tags_bekannt'])}")
        teile.append(f"Titel: {a.get('titel') or ''}")
        if a.get("frage"):
            teile.append(f"Beantwortete Frage: {a['frage']}")
        teile.append(f"Erzählung:\n{a.get('text') or ''}")
        teile.append(
            "Gib die passendste Kategorie an und 2 bis 5 kurze Tags auf Deutsch: Personen, Orte, Themen "
            "oder Ereignisse, je ein bis drei Wörter, keine Sätze. Nur, was in der Erzählung vorkommt."
        )
        return "\n\n".join(teile)

    def _frage_modell(self, system: str, prompt: str, schema: dict, temperatur: float) -> dict:
        import json

        r = httpx.post(
            f"{self.url}/api/chat",
            json={
                "model": self.modell,
                "stream": False,
                "format": schema,
                "keep_alive": "2m",
                # Längere Erzählungen passen sonst nicht ganz hinein
                "options": {"temperature": temperatur, "num_ctx": 8192},
                # Denkende Modelle (qwen3) sollen gleich antworten, sonst dauert es ein Vielfaches
                **({"think": False} if self.modell.startswith("qwen3") else {}),
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            },
            timeout=httpx.Timeout(30, read=600),
        )
        r.raise_for_status()
        return json.loads(r.json()["message"]["content"])

    def erfassen_prompt(self, a: dict) -> str:
        erzaehler = a.get("erzaehler") or "der Erzähler"
        teile = [f"Erzähler: {erzaehler}", f"Titel: {a.get('titel') or ''}"]
        if a.get("frage"):
            teile.append(f"Beantwortete Frage: {a['frage']}")
        if a.get("personen_bekannt"):
            teile.append("Schon bekannte Personen (diese Schreibweise benutzen, wenn dieselbe Person gemeint ist):\n- "
                         + "\n- ".join(a["personen_bekannt"]))
        if a.get("orte_bekannt"):
            teile.append("Schon bekannte Orte (diese Schreibweise benutzen):\n- " + "\n- ".join(a["orte_bekannt"]))
        teile.append(f"Erzählung:\n{a.get('text') or ''}")
        regeln = [
            f"personen: jeder Mensch und jedes Haustier, das in der Erzählung genannt wird, außer {erzaehler} selbst. "
            "Mit Namen, wenn einer genannt wird.",
            "Wird jemand nur über die Verwandtschaft genannt (meine Mama, mein Opa), schreibe das Wort aus Sicht "
            "des Erzählers (Mutter, Opa).",
            "Keine Gruppen (Freunde, Kollegen, Kinder als Gruppe).",
            "orte: Orte mit Namen: Städte, Länder, Straßen, Firmen, Schulen, Lokale. Keine allgemeinen Orte.",
            "Schreibe nur auf, was wörtlich in der Erzählung vorkommt. Nichts dazuerfinden.",
        ]
        beispiele = (
            "Beispiel 1: „Bei Oma Gerda in Münster haben Papa und die Kinder im Biergarten gesessen.“ → "
            '{"personen": ["Oma Gerda", "Vater"], "orte": ["Münster"]}\n'
            "Beispiel 2: „Mit meinem Kumpel Jens und seinem Hund Bello war ich bei Ford in Köln.“ → "
            '{"personen": ["Jens", "Bello"], "orte": ["Ford", "Köln"]}\n'
            "Beispiel 3: „Ich wohne mit Anna in Kiel.“ → "
            '{"personen": ["Anna"], "orte": ["Kiel"]}'
        )
        teile.insert(0, "Regeln:\n- " + "\n- ".join(regeln) + "\n\n" + beispiele)
        return "\n\n".join(teile)

    def erfassen(self, a: dict) -> tuple[list[str], list[str]]:
        schema = {
            "type": "object",
            "properties": {
                "personen": {"type": "array", "items": {"type": "string"}},
                "orte": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["personen", "orte"],
        }
        antwort = self._frage_modell(SYSTEM_TAGS, self.erfassen_prompt(a), schema, 0.0)
        text = (a.get("text") or "").lower()
        erzaehler = (a.get("erzaehler") or "").lower()
        bekannt = {n.split(" (")[0].lower() for n in a.get("personen_bekannt") or []}

        def gefiltert(liste, verwandte: bool) -> list[str]:
            raus: list[str] = []
            for n in liste or []:
                n = " ".join(str(n).split())[:60]
                if n.lower() in (GRUPPEN if verwandte else ALLGEMEINE_ORTE) or (not verwandte and " in " in n):
                    continue
                # Ausgedachtes weglassen: der Name (oder ein Teil davon) muss im Text stehen
                woerter = [w for w in re.split(r"\W+", n.lower()) if len(w) > 2]
                im_text = any(w in text for w in woerter)
                # "Mutter" darf auch für "Mama" stehen, aber nur, wenn so ein Wort im Text vorkommt
                verwandt = verwandte and any(re.search(rf"\b{w}", text) for w in VERWANDTE.get(n.lower(), ()))
                if n and n.lower() != erzaehler and (im_text or verwandt or (verwandte and n.lower() in bekannt and n.lower() not in VERWANDTE)):
                    raus.append(n)
            return raus[:20]

        return gefiltert(antwort.get("personen"), True), gefiltert(antwort.get("orte"), False)

    def nachfragen_prompt(self, a: dict) -> str:
        erzaehler = a.get("erzaehler") or "der Erzähler"
        teile = [f"Erzähler: {erzaehler}", f"Titel: {a.get('titel') or ''}"]
        if a.get("frage"):
            teile.append(f"Beantwortete Frage: {a['frage']}")
        if a.get("passiert"):
            teile.append(f"Wann das war: {a['passiert']}")
        teile.append(
            "Erzählung (automatisch abgeschrieben, Namen und einzelne Wörter können falsch erkannt sein):\n"
            f"{a.get('text') or ''}"
        )
        if a.get("bisherige"):
            teile.append("Diese Nachfragen gab es schon, nichts davon wiederholen:\n- " + "\n- ".join(a["bisherige"]))
        regeln = [
            f"Stelle 3 Nachfragen an {erzaehler}, in natürlichem, gesprochenem Deutsch, in Du-Form.",
            "Gute Nachfragen öffnen eine neue kleine Geschichte: Wer war dieser Mensch, wie war er? "
            "Wie sah es dort aus, wie lief ein typischer Tag oder Abend ab? Wie kam es dazu, wie ging es weiter? "
            "Was hast du damals gedacht oder gefühlt? Wie war das in dieser Zeit (Jahrzehnt, Ort, Alter)?",
            "Knüpfe an etwas an, das in der Erzählung nur kurz vorkommt und mehr Geschichte verspricht, "
            "vor allem an Menschen. Nicht an Nebensächlichkeiten, Missgeschicke oder einzelne Wörter.",
            *(
                # Wer für die Kinder erzählt, nennt die eigenen Eltern oft „Oma“ und „Opa“
                [f"Sprich die Eltern von {erzaehler} als „deine Mutter“ und „dein Vater“ an, auch wenn sie in der "
                 "Erzählung „Oma“ und „Opa“ heißen."]
                if a.get("publikum", "Kinder") == "Kinder"
                else [f"Nenne Menschen so, wie {erzaehler} sie in der Erzählung nennt."]
            ),
            "Jede Frage ist EIN kurzer Satz mit EINEM Fragezeichen, höchstens 15 Wörter. Beginne die Fragen "
            "unterschiedlich. Nicht mit „Wie war es für dich“.",
            "Kein Wort, das du nicht sicher verstehst: Ist ein Name oder Wort offenbar falsch abgeschrieben, "
            "frag nicht danach.",
            "Unterstelle nichts, was nicht erzählt wurde: keine erfundenen Details, Gefühle oder Umstände.",
            "Keine Gedankenstriche, keine Hervorhebungen mit Sternchen.",
            "Nicht fragen, was schon erzählt ist. Keine Coaching- oder Sinnfragen (Was hast du gelernt? "
            "Was bedeutet dir das heute?). Nichts zu Tod, Trauer, Krankheit oder Verlust.",
        ]
        teile.append("Regeln:\n- " + "\n- ".join(regeln))
        # Bewusst ohne Beispielgeschichte: die Modelle übernehmen deren Namen sonst als Teil der Erzählung
        # und ohne Mustersätze: die werden sonst wörtlich übernommen
        teile.append(
            "Jede der 3 Fragen nimmt einen anderen Faden aus genau dieser Erzählung auf und nennt ihn beim Namen "
            "(Person, Ort, Ereignis). Keine Frage, die zu jeder Geschichte passen würde."
        )
        return "\n\n".join(teile)

    def ist_belastend(self, a: dict) -> bool:
        """Eigener Schritt mit nur einer Ja/Nein-Frage: kleine Modelle übersehen das sonst."""
        prompt = (
            f"Erzählung:\n{a.get('text') or ''}\n\n"
            "Geht es in dieser Erzählung hauptsächlich um den Tod eines Menschen oder Tieres, um Trauer, "
            "eine schwere Krankheit, eine Fehlgeburt, Gewalt oder ein anderes sehr belastendes Ereignis? "
            "Antworte mit belastend: true oder false."
        )
        schema = {"type": "object", "properties": {"belastend": {"type": "boolean"}}, "required": ["belastend"]}
        return bool(self._frage_modell(SYSTEM_TAGS, prompt, schema, 0.0).get("belastend"))

    def nachfragen(self, a: dict) -> tuple[bool, list[str]]:
        if a.get("sensibel_pruefen", True) and self.ist_belastend(a):
            return True, []
        schema = {
            "type": "object",
            "properties": {"fragen": {"type": "array", "items": {"type": "string"}}},
            "required": ["fragen"],
        }
        antwort = self._frage_modell(
            system_nachfragen(a.get("rolle", ""), a.get("publikum", "Kinder")), self.nachfragen_prompt(a), schema, 0.5
        )
        fragen = [glaetten(str(f)) for f in antwort.get("fragen") or []]
        return False, [f for f in fragen if f.endswith("?") and len(f) > 8 and not BELASTEND.search(f)][:3]

    def einordnen(self, a: dict) -> tuple[str | None, list[str]]:
        schema = {
            "type": "object",
            "properties": {
                "kategorie": {"type": ["string", "null"]},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["kategorie", "tags"],
        }
        antwort = self._frage_modell(SYSTEM_TAGS, self.prompt(a), schema, 0.2)
        kategorie = antwort.get("kategorie")
        if kategorie not in a["kategorien"]:
            kategorie = None
        tags = [str(t).strip() for t in antwort.get("tags") or [] if str(t).strip()][:5]
        return kategorie, tags


class OpenAITagger(OllamaTagger):
    """Dieselben Prompts über eine OpenAI-kompatible Schnittstelle (/v1/chat/completions).

    Passt zu LM Studio, vLLM, llama.cpp-Server, Ollama (/v1), OpenAI, Mistral, Groq …
    `url` ist die Basisadresse mit /v1, z. B. https://api.mistral.ai/v1.
    """

    def __init__(self, url: str, modell: str, schluessel: str = "", extra: dict | None = None):
        super().__init__(url, modell)
        self.schluessel = schluessel
        # Zusätzliche Felder für die Anfrage. Denkende Modelle (qwen3) sollen gleich antworten:
        # über Ollamas /v1 sonst etwa zehnmal so langsam.
        self.extra = {"reasoning_effort": "none"} if modell.startswith("qwen3") else {}
        self.extra.update(extra or {})
        # Nicht jeder Server kennt json_schema; dann einmal auf json_object zurückfallen
        self._json_schema = True

    def beschreibung(self) -> dict:
        from urllib.parse import urlparse

        return {"art": "openai", "host": urlparse(self.url).hostname, "modell": self.modell, "extern": self.extern}

    def bereit(self, jetzt: float | None = None, abstand: float = 600) -> bool:
        import time

        jetzt = time.monotonic() if jetzt is None else jetzt
        if self._geprueft and jetzt - self._geprueft < abstand:
            return self._bereit
        self._geprueft = jetzt
        try:
            httpx.get(f"{self.url}/models", headers=kopf_mit_schluessel(self.schluessel), timeout=10).raise_for_status()
            self._bereit = True
        except httpx.HTTPError as e:
            if self._bereit:
                log.warning("Sprachmodell unter %s nicht erreichbar (%s), vorerst nur Abschriften", self.url, e)
            self._bereit = False
        return self._bereit

    def _frage_modell(self, system: str, prompt: str, schema: dict, temperatur: float) -> dict:
        import json

        def senden(mit_schema: bool) -> httpx.Response:
            if mit_schema:
                format_ = {"type": "json_schema", "json_schema": {"name": "antwort", "schema": schema}}
                text = prompt
            else:
                format_ = {"type": "json_object"}
                text = f"{prompt}\n\nAntworte als JSON nach diesem Schema: {json.dumps(schema, ensure_ascii=False)}"
            return httpx.post(
                f"{self.url}/chat/completions",
                headers=kopf_mit_schluessel(self.schluessel),
                json={
                    **self.extra,
                    "model": self.modell,
                    "temperature": temperatur,
                    "response_format": format_,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
                },
                timeout=httpx.Timeout(30, read=600),
            )

        r = senden(self._json_schema)
        if r.status_code in (400, 422) and self._json_schema:
            log.info("Server kennt kein json_schema, nehme json_object")
            self._json_schema = False
            r = senden(False)
        r.raise_for_status()
        inhalt = r.json()["choices"][0]["message"]["content"] or "{}"
        # Manche Modelle packen das JSON trotzdem in ```json … ```
        inhalt = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", inhalt)
        return json.loads(inhalt)


def ton_herausziehen(quelle: Path, ziel: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(quelle),
         "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(ziel)],
        check=True,
        capture_output=True,
    )


def ein_auftrag(client: httpx.Client, transcriber: Transcriber, tagger: Tagger | None = None) -> bool:
    """Bearbeitet höchstens einen Auftrag. Gibt zurück, ob es einen gab."""
    r = client.post("/api/worker/auftrag", params={"arten": "abschrift,tags,personen,nachfragen" if tagger else "abschrift"})
    if r.status_code == 204:
        return False
    r.raise_for_status()
    auftrag = r.json()
    aid = auftrag["id"]
    log.info("Auftrag %s: %s", aid, auftrag.get("datei") or auftrag.get("art"))
    try:
        if auftrag.get("art") in ("tags", "personen", "nachfragen"):
            if tagger is None:
                raise RuntimeError("Auftrag für das Sprachmodell, aber keins eingerichtet")
            # Whisper und Sprachmodell passen nicht zusammen auf 6 GB Grafikspeicher
            transcriber.unload()
            start = time.monotonic()
            if not (auftrag.get("text") or "").strip():
                # Nichts erkannt: das Modell würde sich sonst etwas ausdenken
                ergebnis = {}
            elif getattr(tagger, "extern", False) and auftrag.get("nachfragen_modus") == "aus":
                # Für diese Geschichte keine KI-Nachfragen gewollt: dann auch nichts an fremde Dienste
                log.info("Auftrag %s: Geschichte bleibt privat, nicht an %s geschickt", aid, tagger.url)
                ergebnis = {}
            elif auftrag["art"] == "personen":
                personen, orte = tagger.erfassen(auftrag)
                ergebnis = {"personen": personen, "orte": orte}
            elif auftrag["art"] == "tags":
                kategorie, tags = tagger.einordnen(auftrag)
                ergebnis = {"kategorie": kategorie, "tags": tags}
            else:
                sensibel, fragen = tagger.nachfragen(auftrag)
                ergebnis = {"sensibel": sensibel, "fragen": fragen}
            log.info("Auftrag %s: %s in %.0f s", aid, ergebnis, time.monotonic() - start)
            client.post(f"/api/worker/auftrag/{aid}/ergebnis", json=ergebnis).raise_for_status()
            return True
        with tempfile.TemporaryDirectory(prefix="smb-") as tmp:
            quelle = Path(tmp) / ("original" + Path(auftrag["datei"]).suffix)
            with client.stream("GET", auftrag["url"]) as antwort:
                antwort.raise_for_status()
                with quelle.open("wb") as f:
                    for stueck in antwort.iter_bytes():
                        f.write(stueck)
            wav = Path(tmp) / "ton.wav"
            ton_herausziehen(quelle, wav)
            start = time.monotonic()
            sprache, segmente = transcriber.transcribe(wav, auftrag.get("hinweis", ""))
            log.info("Auftrag %s: %d Segmente in %.0f s", aid, len(segmente), time.monotonic() - start)
        client.post(f"/api/worker/auftrag/{aid}/ergebnis", json={"sprache": sprache, "segmente": segmente}).raise_for_status()
    except Exception as e:
        log.exception("Auftrag %s fehlgeschlagen", aid)
        fehler = e.stderr.decode(errors="replace") if isinstance(e, subprocess.CalledProcessError) and e.stderr else repr(e)
        try:
            client.post(f"/api/worker/auftrag/{aid}/fehler", json={"fehler": fehler})
        except httpx.HTTPError:
            pass
    return True
