"""Eine `geschichte.md`: YAML-Kopf (für die App) und Markdown-Text (für Menschen).

Jede Aufnahme hat im Text einen eigenen Abschnitt zwischen zwei Markierungen:

    <!-- aufnahme: 2026-12-18_anna.webm -->
    ## Anna erzählt am 18.12.2026
    [Aufnahme anhören](2026-12-18_anna.webm)

    *(Abschrift folgt.)*
    <!-- /aufnahme -->

Die Abschrift ersetzt nur den Platzhalter. Was jemand von Hand geändert hat,
überschreibt die App nie.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

PLATZHALTER = "*(Abschrift folgt.)*"
LEER = "*(In dieser Aufnahme wurde nichts erkannt.)*"

_FM = re.compile(r"\A---\n(.*?)\n---\n?(.*)\Z", re.S)
_FOTOS = re.compile(r"<!-- fotos -->\n.*?<!-- /fotos -->\n?", re.S)
_BLOCK = re.compile(
    r"<!-- aufnahme: (?P<datei>[^>]+?) -->\n(?P<inhalt>.*?)<!-- /aufnahme -->", re.S
)

# Reihenfolge der Felder im YAML-Kopf
FELDER = [
    "id",
    "titel",
    "passiert",
    "orte",
    "personen",
    "frage",
    "gefragt_von",
    "kategorie",
    "tags",
    "freigabe",
    "freigegeben_fuer",
    "erstellt",
    "archiviert",
    "ki_tags",
    "nur_zuhause",
    # bis Version 0.2.0: Nachfragen der KI, stehen noch in älteren Dateien
    "nachfragen_modus",
    "nachfragen",
    "ki_nachfragen",
    "ki_sensibel",
    "ki_personen",
    "ki_verworfen",
    "fotos",
    "aufnahmen",
]


# Steht nur über älteren Antworten, als die KI noch nachfragte (bis Version 0.2.0)
NACHFRAGE = "*Nachfrage: "


def _ist_kopf(zeile: str, link: re.Pattern) -> bool:
    """Überschrift, Nachfrage und Link eines Abschnitts gehören nicht zur Abschrift."""
    z = zeile.strip()
    return zeile.startswith("## ") or z.startswith(NACHFRAGE) or bool(link.match(z))


def _normalisieren(wert):
    """YAML macht aus 2026-12-18 ein Datum und aus 1998 eine Zahl. Wir wollen Text."""
    if isinstance(wert, (dt.date, dt.datetime)):
        return wert.isoformat()
    if isinstance(wert, int) and not isinstance(wert, bool):
        return str(wert)
    if isinstance(wert, list):
        return [_normalisieren(w) for w in wert]
    if isinstance(wert, dict):
        return {k: _normalisieren(v) for k, v in wert.items()}
    return wert


@dataclass
class StoryFile:
    meta: dict = field(default_factory=dict)
    body: str = ""

    # --- Lesen und Schreiben -------------------------------------------------

    @classmethod
    def parse(cls, text: str) -> "StoryFile":
        text = text.replace("\r\n", "\n")
        m = _FM.match(text)
        if not m:
            return cls(meta={}, body=text)
        meta = yaml.safe_load(m.group(1)) or {}
        if not isinstance(meta, dict):
            meta = {}
        return cls(meta=_normalisieren(meta), body=m.group(2).lstrip("\n"))

    @classmethod
    def load(cls, path: Path) -> "StoryFile":
        return cls.parse(path.read_text(encoding="utf-8"))

    def dump(self) -> str:
        geordnet = {k: self.meta[k] for k in FELDER if k in self.meta}
        geordnet.update({k: v for k, v in self.meta.items() if k not in geordnet})
        kopf = yaml.safe_dump(
            geordnet, allow_unicode=True, sort_keys=False, default_flow_style=None, width=1000
        )
        body = self.body if self.body.endswith("\n") else self.body + "\n"
        return f"---\n{kopf}---\n\n{body.lstrip(chr(10))}"

    def save(self, path: Path) -> None:
        tmp = path.with_suffix(".md.tmp")
        tmp.write_text(self.dump(), encoding="utf-8")
        tmp.replace(path)

    # --- Felder --------------------------------------------------------------

    @property
    def aufnahmen(self) -> list[dict]:
        a = self.meta.get("aufnahmen")
        if not isinstance(a, list):
            a = []
            self.meta["aufnahmen"] = a
        return a

    def aufnahme(self, datei: str) -> dict | None:
        for a in self.aufnahmen:
            if isinstance(a, dict) and a.get("datei") == datei:
                return a
        return None

    # --- Text ----------------------------------------------------------------

    def set_titel(self, neu: str) -> None:
        alt = self.meta.get("titel", "")
        self.meta["titel"] = neu
        zeilen = self.body.split("\n")
        for i, z in enumerate(zeilen):
            if z.startswith("# "):
                if z[2:].strip() == str(alt).strip():
                    zeilen[i] = f"# {neu}"
                break
        self.body = "\n".join(zeilen)

    def add_block(self, datei: str, ueberschrift: str, link_text: str) -> None:
        block = (
            f"<!-- aufnahme: {datei} -->\n"
            f"## {ueberschrift}\n"
            f""
            f"[{link_text}]({datei})\n\n"
            f"{PLATZHALTER}\n"
            f"<!-- /aufnahme -->\n"
        )
        self.body = self.body.rstrip("\n") + "\n\n" + block

    def set_fotos_block(self, fotos: list[dict]) -> None:
        """Schreibt den Foto-Abschnitt neu (direkt unter dem Titel), damit die Fotos
        auch in jedem Markdown-Programm zu sehen sind. Ohne Fotos verschwindet er."""
        teile = []
        for f in fotos:
            text = " ".join(str(f.get("beschreibung") or "").split())
            alt = text.replace("[", "(").replace("]", ")") or "Foto"
            teile.append(f"![{alt}]({f['datei']})" + (f"\n*{text}*" if text else ""))
        block = "<!-- fotos -->\n## Fotos\n\n" + "\n\n".join(teile) + "\n<!-- /fotos -->\n" if teile else ""
        if _FOTOS.search(self.body):
            self.body = _FOTOS.sub(lambda m: block, self.body, count=1)
            self.body = re.sub(r"\n{3,}", "\n\n", self.body)
            return
        if not block:
            return
        zeilen = self.body.split("\n")
        for i, z in enumerate(zeilen):
            if z.startswith("# "):
                zeilen.insert(i + 1, "\n" + block.rstrip("\n"))
                self.body = "\n".join(zeilen)
                return
        self.body = block + "\n" + self.body

    def blocks(self) -> dict[str, str]:
        return {m.group("datei"): m.group("inhalt") for m in _BLOCK.finditer(self.body)}

    def set_abschrift(self, datei: str, text: str) -> bool:
        """Setzt die Abschrift, aber nur, wenn dort noch der Platzhalter steht."""
        ersetzt = False

        def ersetze(m: re.Match) -> str:
            nonlocal ersetzt
            if m.group("datei") != datei or PLATZHALTER not in m.group("inhalt"):
                return m.group(0)
            ersetzt = True
            inhalt = m.group("inhalt").replace(PLATZHALTER, text.strip() or LEER, 1)
            return f"<!-- aufnahme: {datei} -->\n{inhalt}<!-- /aufnahme -->"

        self.body = _BLOCK.sub(ersetze, self.body)
        return ersetzt

    def ersetze_abschrift(self, datei: str, text: str) -> bool:
        """Ersetzt den lesbaren Text eines Abschnitts. Überschrift und Link bleiben."""
        link = re.compile(r"^\[[^\]]*\]\(" + re.escape(datei) + r"\)$")
        ersetzt = False

        def ersetze(m: re.Match) -> str:
            nonlocal ersetzt
            if m.group("datei") != datei:
                return m.group(0)
            ersetzt = True
            kopf = [z for z in m.group("inhalt").split("\n") if _ist_kopf(z, link)]
            neu = "\n".join(kopf) + "\n\n" + (text.strip() or LEER) + "\n"
            return f"<!-- aufnahme: {datei} -->\n{neu}<!-- /aufnahme -->"

        self.body = _BLOCK.sub(ersetze, self.body)
        return ersetzt

    def erzaehlt(self, datei: str) -> str | None:
        """Wie abschrift_text, aber ohne den Hinweis „nichts erkannt“."""
        text = self.abschrift_text(datei)
        return None if text == LEER else text

    def abschrift_text(self, datei: str) -> str | None:
        """Der lesbare Text eines Abschnitts, ohne Überschrift und Link."""
        inhalt = self.blocks().get(datei)
        if inhalt is None:
            return None
        link = re.compile(r"^\[[^\]]*\]\(" + re.escape(datei) + r"\)$")
        zeilen = [z for z in inhalt.split("\n") if not _ist_kopf(z, link)]
        text = "\n".join(zeilen).strip()
        return None if text in ("", PLATZHALTER) else text
