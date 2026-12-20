"""Suche über alle Geschichten: Titel, Erzähltes, Namen, Schlagworte, Fotos.

Groß/klein und Umlautpunkte sind egal („munster“ findet „Münster“). Bei mehreren Wörtern
müssen alle vorkommen, egal wo in der Geschichte.
"""

from __future__ import annotations

from smb_shared import StoryFile
from smb_shared.archive import fotos_von, tags_aufraeumen
from smb_shared.verzeichnis import namen_liste

_FALTEN = str.maketrans("äöüàáâãåçèéêëìíîïñòóôõùúûýÿ", "aouaaaaaceeeeiiiinoooouuuyy") | {ord("ß"): "ss"}
VORHER, NACHHER = 45, 110


def falten(text: str) -> str:
    return text.lower().translate(_FALTEN)


def felder(sf: StoryFile) -> list[list[str]]:
    """Was durchsucht wird, als [Bezeichnung, Text]. Erzähltes zuerst: daraus kommt am liebsten der Ausschnitt."""
    m = sf.meta
    raus = []
    for a in sf.aufnahmen:
        if isinstance(a, dict) and a.get("datei"):
            raus.append(["", sf.erzaehlt(a["datei"]) or ""])
    raus += [["Foto", str(f.get("beschreibung") or "")] for f in fotos_von(sf)]
    raus += [
        ["Menschen", ", ".join(namen_liste(m.get("personen")))],
        ["Orte", ", ".join(namen_liste(m.get("orte")))],
        ["Schlagworte", ", ".join(tags_aufraeumen(m.get("tags")))],
        ["Abschnitt", str(m.get("kategorie") or "")],
        ["Frage", str(m.get("frage") or "")],
        ["Titel", str(m.get("titel") or "")],
    ]
    return [[name, " ".join(text.split())] for name, text in raus if text.strip()]


def woerter(anfrage: str) -> list[str]:
    return falten(anfrage).split()


def _ausschnitt(name: str, text: str, wort: str) -> dict:
    stelle = falten(text).index(wort)
    # „ß“ wird beim Falten länger, darum die Stelle im Original abzählen
    start = laenge = 0
    while laenge < stelle:
        laenge += len(falten(text[start]))
        start += 1
    ende, laenge = start, 0
    while laenge < len(wort) and ende < len(text):
        laenge += len(falten(text[ende]))
        ende += 1
    von, bis = max(0, start - VORHER), min(len(text), ende + NACHHER)
    # Nicht mitten im Wort anfangen oder aufhören
    if von > 0:
        von = text.find(" ", von, start) + 1 or start
    if bis < len(text):
        bis = max(text.rfind(" ", ende, bis), ende)
    return {
        "feld": name,
        "vor": ("… " if von > 0 else "") + text[von:start],
        "treffer": text[start:ende],
        "nach": text[ende:bis] + (" …" if bis < len(text) else ""),
    }


def treffer(inhalt: list[list[str]], gesucht: list[str]) -> dict | None:
    """None: passt nicht. Sonst der Ausschnitt um die erste Fundstelle."""
    gefaltet = [falten(text) for _, text in inhalt]
    if not gesucht or not all(any(w in g for g in gefaltet) for w in gesucht):
        return None
    # Am aussagekräftigsten ist das Feld, in dem die meisten der Wörter stehen
    i = max(range(len(inhalt)), key=lambda n: (sum(w in gefaltet[n] for w in gesucht), -n))
    return _ausschnitt(*inhalt[i], next(w for w in gesucht if w in gefaltet[i]))
