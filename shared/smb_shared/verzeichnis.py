"""Personen und Orte.

In jeder Geschichte stehen die vorkommenden Namen schlicht im Kopf (`personen:`, `orte:`).
Wer mehr über eine Person oder einen Ort festhält, bekommt eine eigene Datei:

    archiv/<nutzer>/personen/erika.md
    archiv/<nutzer>/orte/hamburg.md

Darin stehen Name, andere Namen (`auch:`, z. B. „Mama“ für „Mutter“), Beziehung,
Lebensdaten und freie Notizen. Geschichten müssen dafür nicht geändert werden: Benennt
man jemanden um oder führt zwei Einträge zusammen, landet der alte Name unter `auch:`.
"""

from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path

from .slug import slugify
from .storyfile import StoryFile

ARTEN = ("personen", "orte")
FELDER = {"personen": ("beziehung", "lebensdaten"), "orte": ()}
MAX_NAMEN = 40
PAPIERKORB = "papierkorb"


def name_sauber(n) -> str:
    return " ".join(str(n or "").replace("#", " ").split())[:60]


def namen_liste(liste) -> list[str]:
    """Ohne Leeres und Doppeltes (Groß/klein egal), Reihenfolge bleibt."""
    if not isinstance(liste, list):
        return []
    sauber: list[str] = []
    gesehen: set[str] = set()
    for n in liste:
        n = name_sauber(n)
        if n and n.lower() not in gesehen:
            gesehen.add(n.lower())
            sauber.append(n)
    return sauber[:MAX_NAMEN]


def _pruefe_art(art: str) -> None:
    if art not in ARTEN:
        raise ValueError("Unbekannte Art")


class Verzeichnis:
    def __init__(self, root: Path, lock):
        self.root = Path(root)
        self.lock = lock

    def ordner(self, user: str, art: str) -> Path:
        _pruefe_art(art)
        return self.root / user / art

    def _lesen(self, pfad: Path, art: str) -> dict:
        sf = StoryFile.load(pfad)
        m = sf.meta
        zeilen = sf.body.strip("\n").split("\n")
        if zeilen and zeilen[0].startswith("# "):
            zeilen = zeilen[1:]
        e = {
            "name": name_sauber(m.get("name")) or pfad.stem,
            "auch": namen_liste(m.get("auch")),
            "notiz": "\n".join(zeilen).strip(),
            "datei": pfad.name,
        }
        for f in FELDER[art]:
            e[f] = str(m.get(f) or "").strip()
        return e

    def alle(self, user: str, art: str) -> list[dict]:
        o = self.ordner(user, art)
        if not o.is_dir():
            return []
        eintraege = []
        for p in sorted(o.glob("*.md")):
            try:
                eintraege.append(self._lesen(p, art))
            except Exception:
                continue
        return eintraege

    def finde(self, user: str, art: str, name: str) -> dict | None:
        """Eintrag zu einem Namen oder einem seiner anderen Namen."""
        n = name_sauber(name).lower()
        for e in self.alle(user, art):
            if e["name"].lower() == n or n in (a.lower() for a in e["auch"]):
                return e
        return None

    def _schreiben(self, user: str, art: str, e: dict, alte_datei: str | None) -> dict:
        o = self.ordner(user, art)
        o.mkdir(parents=True, exist_ok=True)
        basis = slugify(e["name"])
        datei = f"{basis}.md"
        n = 2
        while (o / datei).exists() and datei != alte_datei:
            datei = f"{basis}-{n}.md"
            n += 1
        meta = {"name": e["name"]}
        if e["auch"]:
            meta["auch"] = e["auch"]
        for f in FELDER[art]:
            if e.get(f):
                meta[f] = e[f]
        sf = StoryFile(meta=meta, body=f"# {e['name']}\n\n{e['notiz'].strip()}\n" if e["notiz"].strip() else f"# {e['name']}\n")
        sf.save(o / datei)
        if alte_datei and alte_datei != datei and (o / alte_datei).exists():
            (o / alte_datei).unlink()
        return self._lesen(o / datei, art)

    def speichern(self, user: str, art: str, name: str, daten: dict) -> dict:
        """Legt den Eintrag zu `name` an oder ändert ihn. Ein neuer Name ersetzt den alten,
        der alte bleibt unter `auch:` erhalten, damit die Geschichten weiter passen."""
        with self.lock:
            alt = self.finde(user, art, name)
            neu_name = name_sauber(daten.get("name")) or (alt["name"] if alt else name_sauber(name))
            if not neu_name:
                raise ValueError("Name fehlt")
            andere = self.finde(user, art, neu_name)
            if andere and (not alt or andere["datei"] != alt["datei"]):
                raise ValueError(f"„{neu_name}“ gibt es schon. Zum Zusammenlegen „Zusammenführen“ nehmen.")
            auch = namen_liste(daten.get("auch") if daten.get("auch") is not None else (alt or {}).get("auch", []))
            for frueher in (alt["name"] if alt else None, name_sauber(name)):
                if frueher and frueher.lower() != neu_name.lower() and frueher.lower() not in (a.lower() for a in auch):
                    auch.append(frueher)
            e = {
                "name": neu_name,
                "auch": [a for a in auch if a.lower() != neu_name.lower()],
                "notiz": str(daten.get("notiz") if daten.get("notiz") is not None else (alt or {}).get("notiz", ""))[:20000],
            }
            for f in FELDER[art]:
                wert = daten.get(f) if daten.get(f) is not None else (alt or {}).get(f, "")
                e[f] = " ".join(str(wert).split())[:200]
            return self._schreiben(user, art, e, alt["datei"] if alt else None)

    def zusammenfuehren(self, user: str, art: str, von: str, nach: str, heute: dt.date | None = None) -> dict:
        """`von` geht in `nach` auf: Namen werden zu anderen Namen, Notizen hängen sich an."""
        with self.lock:
            a = self.finde(user, art, von) or {"name": name_sauber(von), "auch": [], "notiz": "", "datei": None}
            b = self.finde(user, art, nach)
            if not a["name"] or not name_sauber(nach):
                raise ValueError("Name fehlt")
            if b and a.get("datei") and b["datei"] == a["datei"]:
                raise ValueError("Das ist schon derselbe Eintrag")
            b = b or {"name": name_sauber(nach), "auch": [], "notiz": "", "datei": None}
            auch = namen_liste(b["auch"] + [a["name"]] + a["auch"])
            notiz = b["notiz"]
            if a["notiz"]:
                notiz = (notiz + "\n\n" if notiz else "") + a["notiz"]
            e = {"name": b["name"], "auch": [x for x in auch if x.lower() != b["name"].lower()], "notiz": notiz}
            for f in FELDER[art]:
                e[f] = b.get(f) or a.get(f) or ""
            ergebnis = self._schreiben(user, art, e, b.get("datei"))
            if a.get("datei"):
                korb = self.root / user / PAPIERKORB
                korb.mkdir(parents=True, exist_ok=True)
                tag = (heute or dt.date.today()).isoformat()
                shutil.move(str(self.ordner(user, art) / a["datei"]), korb / f"{art}_{tag}_{a['datei']}")
            return ergebnis

    def zuordnung(self, user: str, art: str) -> dict[str, str]:
        """Kleingeschriebener Name oder anderer Name → Hauptname."""
        z: dict[str, str] = {}
        for e in self.alle(user, art):
            z.setdefault(e["name"].lower(), e["name"])
            for a in e["auch"]:
                z.setdefault(a.lower(), e["name"])
        return z
