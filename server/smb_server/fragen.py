"""Fragenkatalog: Markdown-Dateien in `fragen/`, eine pro Lebensabschnitt.

    # Kindheit
    - Was ist deine früheste Erinnerung?

Die Überschriften sind zugleich die Kategorien für Geschichten. Fragen aus
Dateien, die mit `00` beginnen, kommen vor allen anderen dran (z. B. das
„Stell dich kurz vor“ für neue Nutzer).
"""

from __future__ import annotations

import datetime as dt
import hashlib
from dataclasses import dataclass
from pathlib import Path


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


def frage_des_tages(offen: list[Frage], tag: dt.date, ueberspringen: int = 0) -> Frage | None:
    if not offen:
        return None
    vorab = [f for f in offen if f.zuerst]
    if vorab and ueberspringen == 0:
        return vorab[0]
    rest = [f for f in offen if not f.zuerst] or offen
    start = int(hashlib.sha256(tag.isoformat().encode()).hexdigest(), 16)
    return rest[(start + ueberspringen) % len(rest)]
