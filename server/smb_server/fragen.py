"""Fragenkatalog: Markdown-Dateien in `fragen/`, eine pro Lebensabschnitt.

    # Kindheit
    - Was ist deine früheste Erinnerung?

Die Überschriften sind zugleich die Kategorien für Geschichten. Fragen aus
Dateien, die mit `00` beginnen, kommen vor allen anderen dran (z. B. das
„Stell dich kurz vor“ für neue Nutzer).

Wer den Katalog in der App ändert, bekommt eine eigene Fassung als eine Datei im
Archiv (`<nutzer>/fragen.md`). Sie ersetzt den mitgelieferten Katalog ganz. Das
gleiche Format hat der Export:

    # Kindheit
    - (zuerst) Stell dich kurz vor.
    - Was ist deine früheste Erinnerung?
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
from dataclasses import dataclass
from itertools import zip_longest
from pathlib import Path

DATEI = "fragen.md"
EIGENE = "Eigene Fragen"
MAX_FRAGE = 500
MAX_ABSCHNITT = 100
MAX_FRAGEN = 2000
_UEBERSCHRIFT = re.compile(r"^#{1,6}\s+(.+)$")
_PUNKT = re.compile(r"^(?:[-*•+]|\d+[.)])\s+(.+)$")
_ZUERST = re.compile(r"^\(zuerst\)\s*", re.I)
KOPF = (
    "<!-- Eigener Fragenkatalog von SaveMyBrain. Eine Überschrift je Lebensabschnitt,\n"
    "eine Zeile mit Strich je Frage. (zuerst) kommt vor allen anderen Fragen dran. -->\n"
)


@dataclass
class Frage:
    id: str
    text: str
    abschnitt: str
    zuerst: bool = False


def frage_id(text: str) -> str:
    return hashlib.sha1(text.strip().encode()).hexdigest()[:10]


def lade_fragen(ordner: Path) -> list[Frage]:
    fragen: list[Frage] = []
    if not ordner.is_dir():
        return fragen
    for datei in sorted(ordner.glob("*.md")):
        abschnitt = datei.stem
        zuerst = datei.stem.startswith("00")
        for zeile in datei.read_text(encoding="utf-8").splitlines():
            z = zeile.strip()
            if z.startswith("# "):
                abschnitt = z[2:].strip()
            elif z.startswith("- "):
                text = z[2:].strip()
                if text:
                    fragen.append(Frage(frage_id(text), text, abschnitt, zuerst))
    return fragen


def kategorien(fragen: list[Frage]) -> list[str]:
    """Die Lebensabschnitte in der Reihenfolge der Dateien, ohne die Start-Fragen."""
    namen: list[str] = []
    for f in fragen:
        if not f.zuerst and f.abschnitt not in namen:
            namen.append(f.abschnitt)
    for f in fragen:
        if f.abschnitt not in namen:
            namen.append(f.abschnitt)
    return namen


def gemischt(fragen: list[Frage], tag: dt.date) -> list[Frage]:
    """Jeden Tag eine andere, am selben Tag gleiche Reihenfolge.

    Reihum eine Frage aus jedem Abschnitt, damit nicht viele zum selben Thema aufeinander folgen.
    """

    def los(text: str) -> str:
        return hashlib.sha256(f"{tag.isoformat()} {text}".encode()).hexdigest()

    abschnitte: dict[str, list[Frage]] = {}
    for f in sorted(fragen, key=lambda f: los(f.text)):
        abschnitte.setdefault(f.abschnitt, []).append(f)
    stapel = [abschnitte[name] for name in sorted(abschnitte, key=los)]
    return [f for runde in zip_longest(*stapel) for f in runde if f is not None]


def frage_des_tages(offen: list[Frage], tag: dt.date, ueberspringen: int = 0) -> Frage | None:
    if not offen:
        return None
    reihe = [f for f in offen if f.zuerst] + gemischt([f for f in offen if not f.zuerst], tag)
    return reihe[ueberspringen % len(reihe)]


# --- Eigener Katalog -------------------------------------------------------------


@dataclass
class Abschnitt:
    name: str
    fragen: list[Frage]


def _glatt(text: str) -> str:
    return " ".join(text.split())


def ordnen(paare: list[tuple[str, list[tuple[str, bool]]]]) -> list[Abschnitt]:
    """Räumt auf: gleiche Abschnitte zusammen, doppelte und leere Fragen weg. ValueError bei zu langen Texten."""
    abschnitte: dict[str, Abschnitt] = {}
    gesehen: set[str] = set()
    for name, fragen in paare:
        name = _glatt(name).lstrip("# ")
        if not name:
            raise ValueError("Ein Abschnitt hat keinen Namen.")
        if len(name) > MAX_ABSCHNITT:
            raise ValueError(f"Der Name eines Abschnitts ist zu lang: „{name[:60]}…“")
        a = abschnitte.setdefault(name.lower(), Abschnitt(name, []))
        for text, zuerst in fragen:
            text = _glatt(text)
            if not text or text.lower() in gesehen:
                continue
            if len(text) > MAX_FRAGE:
                raise ValueError(f"Eine Frage hat mehr als {MAX_FRAGE} Zeichen: „{text[:60]}…“")
            gesehen.add(text.lower())
            a.fragen.append(Frage(frage_id(text), text, a.name, zuerst))
    if len(gesehen) > MAX_FRAGEN:
        raise ValueError(f"Mehr als {MAX_FRAGEN} Fragen gehen nicht.")
    return list(abschnitte.values())


def lesen(text: str) -> list[Abschnitt]:
    """Liest das Markdown-Format. Nachsichtig: auch `*` und `1.` als Aufzählung oder einfach eine Frage pro Zeile."""
    text = re.sub(r"<!--.*?-->", "", text.lstrip("\ufeff"), flags=re.S)
    zeilen = [z.strip() for z in text.splitlines()]
    mit_punkten = any(_PUNKT.match(z) for z in zeilen)
    paare: list[tuple[str, list[tuple[str, bool]]]] = []
    for z in zeilen:
        if m := _UEBERSCHRIFT.match(z):
            paare.append((m[1], []))
            continue
        m = _PUNKT.match(z)
        frage = m[1] if m else "" if mit_punkten else z
        if not frage:
            continue
        if not paare:
            paare.append((EIGENE, []))
        paare[-1][1].append((_ZUERST.sub("", frage), bool(_ZUERST.match(frage))))
    return ordnen(paare)


def schreiben(abschnitte: list[Abschnitt]) -> str:
    teile = [KOPF]
    for a in abschnitte:
        teile.append(f"\n# {a.name}\n\n" + "".join(f"- {'(zuerst) ' if f.zuerst else ''}{f.text}\n" for f in a.fragen))
    return "".join(teile)


def gliedern(fragen: list[Frage]) -> list[Abschnitt]:
    return [Abschnitt(k, [f for f in fragen if f.abschnitt == k]) for k in kategorien(fragen)]


def ergaenzen(alt: list[Abschnitt], neu: list[Abschnitt]) -> list[Abschnitt]:
    """Neue Fragen hinten anfügen, Vorhandenes bleibt."""
    return ordnen([(a.name, [(f.text, f.zuerst) for f in a.fragen]) for a in [*alt, *neu]])


def anzahl(abschnitte: list[Abschnitt]) -> int:
    return sum(len(a.fragen) for a in abschnitte)
