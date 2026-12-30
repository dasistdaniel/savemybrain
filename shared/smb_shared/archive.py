"""Die Ordnerstruktur des Archivs.

    archiv/
    ├── LIES-MICH-ZUERST.md
    └── <nutzer>/geschichten/<jahr oder ohne-datum>/<ordner>/
        ├── geschichte.md
        ├── 2026-12-18_anna.webm   (Original, wird nie verändert)
        └── 2026-12-18_anna.vtt    (Abschrift mit Zeitmarken)
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
import secrets
import shutil
import threading
from pathlib import Path
from typing import Iterator

from .slug import slugify
from .storyfile import StoryFile
from .verzeichnis import ARTEN, Verzeichnis, namen_liste

GESCHICHTE = "geschichte.md"
OHNE_DATUM = "ohne-datum"
# Dieses Schlagwort macht eine Geschichte zum Tagebucheintrag, mit eigenem Zeitstrahl in der App
TAGEBUCH = "Tagebuch"
_PASSIERT = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")

ENDUNGEN = {
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/mp4": ".m4a",
    "audio/mpeg": ".mp3",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "video/webm": ".webm",
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
}

LIES_MICH = """\
# Lies mich zuerst

Dies ist ein Erinnerungsarchiv. Menschen haben hier Geschichten aus ihrem Leben
erzählt, damit sie nicht verloren gehen.

Du brauchst kein besonderes Programm, um es zu lesen.

## So ist es aufgebaut

- Jede Person hat einen eigenen Ordner, zum Beispiel `anna/`.
- Darin liegt `geschichten/`, sortiert nach dem Jahr, in dem etwas **passiert** ist.
  Geschichten ohne bekanntes Jahr liegen in `ohne-datum/`.
- Jede Geschichte ist ein Ordner mit:
  - `geschichte.md`: die Geschichte als Text. Öffnen mit jedem Texteditor.
    Oben zwischen den `---` stehen Angaben wie Titel und Datum.
  - den Originalaufnahmen (`.webm`, `.m4a`, `.mp4` …). Abspielen zum Beispiel mit VLC.
  - `.vtt`-Dateien: die Abschrift mit Zeitmarken. Ein Videoplayer zeigt sie als Untertitel.
  - Fotos (`foto-….jpg` und andere), unverändert wie hochgeladen.
- `personen/` und `orte/`: je eine Datei zu Menschen und Orten, die in den Geschichten
  vorkommen, mit Notizen. Unter `auch:` stehen andere Namen derselben Person, etwa „Mama“.
  Welche Geschichte wen erwähnt, steht oben in jeder `geschichte.md` unter `personen:` und `orte:`.
- `fragen.md`: die Fragen, die zum Erzählen gestellt werden (nur, wenn sie angepasst wurden).
- `archiviert/`: Geschichten, die jemand löschen wollte, die aber noch da sind. Aufgebaut wie oben.
- `papierkorb/`: Entferntes wie Fotos und alte Fragenlisten landet hier, statt gelöscht zu werden.

Am schönsten ist es, die Aufnahmen anzuhören. Die Abschriften hat ein Computer
erstellt und sie können Fehler enthalten.

Tipp: Mit dem Programm Obsidian lässt sich dieser Ordner bequem durchblättern.
"""


def neue_id() -> str:
    return secrets.token_hex(5)


def pruefe_passiert(passiert: str | None) -> str | None:
    if passiert in (None, ""):
        return None
    passiert = str(passiert).strip()
    if not _PASSIERT.match(passiert):
        raise ValueError("passiert muss JJJJ, JJJJ-MM oder JJJJ-MM-TT sein")
    return passiert


NAMEN = "namen.txt"
NAMEN_KOPF = (
    "# Namen und Wörter, die beim Abschreiben richtig erkannt werden sollen.\n"
    "# Ein Eintrag pro Zeile. Zeilen mit # werden ignoriert.\n"
)
MAX_NAMEN = 150


def namen_aufraeumen(zeilen: list[str]) -> list[str]:
    """Kommas und Zeilen trennen, Leeres und Doppeltes weg, Reihenfolge bleibt."""
    namen: list[str] = []
    gesehen: set[str] = set()
    for zeile in zeilen:
        if zeile.strip().startswith("#"):
            continue
        for teil in zeile.split(","):
            n = " ".join(teil.split())[:60]
            if n and n.lower() not in gesehen:
                gesehen.add(n.lower())
                namen.append(n)
    return namen[:MAX_NAMEN]


# Prüfsummen früherer Fassungen von LIES_MICH
FRUEHERE_LIES_MICH = {
    "d6ceee12f69673063197ead7b10037bbb82133560cd011f26454fd48dc0272c7",
    "57cdb3058b2255add374ea5da711a6048f2bbc131a75ea70a8b909ddf4ac535c",
    "91cb2b2b1cafe31a07792f3888595e11bbc00cca3ab99a8cdebff7889a2810b0",
    "805af8879abedfe16ce39875faf02968a87f1aeae4c8209f29d9e7fe414aa801",
}

FOTO_ENDUNGEN = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/heic": ".heic",
    "image/heif": ".heif",
}
PAPIERKORB = "papierkorb"
ARCHIVIERT = "archiviert"
# So lange bleibt eine archivierte Geschichte vor dem endgültigen Löschen geschützt
FRIST_TAGE = 30


def freigegeben_fuer(meta: dict) -> list[str]:
    """Kennungen der Zugänge, auf die eine Freigabe beschränkt ist.

    Bei `freigabe: nach-meinem-tod` heißt eine leere Liste: für alle. Steht in der Datei etwas
    Unlesbares, kommt deshalb eine Kennung zurück, die auf niemanden passt."""
    if meta.get("freigabe") not in ("personen", "nach-meinem-tod") or not meta.get("freigegeben_fuer"):
        return []
    liste = meta["freigegeben_fuer"]
    raus = [str(e["zugang"]) for e in liste if isinstance(e, dict) and e.get("zugang")] if isinstance(liste, list) else []
    return raus or ["?"]


def fotos_von(sf: StoryFile) -> list[dict]:
    liste = sf.meta.get("fotos")
    if not isinstance(liste, list):
        return []
    return [f for f in liste if isinstance(f, dict) and f.get("datei")]


MAX_TAGS = 20


def nur_zuhause(sf: StoryFile) -> bool:
    """Diese Geschichte geht an kein fremdes Sprachmodell.

    Bis Version 0.2.0 stand das als "nachfragen_modus: aus" in der Datei, das gilt weiter.
    """
    return bool(sf.meta.get("nur_zuhause")) or sf.meta.get("nachfragen_modus") == "aus"


def frei_ab(sf: StoryFile) -> dt.date | None:
    """Ab wann eine archivierte Geschichte ohne Passwort gelöscht werden darf. None: Datum fehlt, also nie."""
    try:
        return dt.date.fromisoformat(str(sf.meta.get("archiviert"))[:10]) + dt.timedelta(days=FRIST_TAGE)
    except ValueError:
        return None


def tags_aufraeumen(tags) -> list[str]:
    """Kurze Schlagwörter: ohne #, ohne Doppelte (Groß/klein egal), höchstens 20."""
    if not isinstance(tags, list):
        return []
    sauber: list[str] = []
    gesehen: set[str] = set()
    for t in tags:
        t = " ".join(str(t).replace("#", " ").split())[:40]
        if t and t.lower() not in gesehen:
            gesehen.add(t.lower())
            sauber.append(t)
    return sauber[:MAX_TAGS]


def whisper_hinweis(titel: str | None, frage: str | None, namen: list[str]) -> str:
    """Whisper behält vom Hinweis nur das Ende, darum stehen die Namen hinten."""
    teile = [x.strip() for x in (titel, frage) if x and x.strip()]
    if len(teile) == 2 and teile[0] == teile[1]:
        teile = teile[:1]
    if namen:
        teile.append("Namen: " + ", ".join(namen))
    return " ".join(t if t[-1] in ".?!" else t + "." for t in teile)


class Archive:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.lock = threading.RLock()
        self.verzeichnis = Verzeichnis(self.root, self.lock)

    # --- Pfade ---------------------------------------------------------------

    def geschichten_dir(self, user: str) -> Path:
        return self.root / user / "geschichten"

    def _ordner_fuer(self, user: str, titel: str, passiert: str | None, alt: Path | None = None) -> Path:
        jahr = passiert[:4] if passiert else OHNE_DATUM
        name = f"{passiert}_{slugify(titel)}" if passiert else slugify(titel)
        basis = self.geschichten_dir(user) / jahr
        ziel = basis / name
        n = 2
        while ziel.exists() and ziel != alt:
            ziel = basis / f"{name}-{n}"
            n += 1
        return ziel

    # --- Namensliste ----------------------------------------------------------
    # Namen und seltene Wörter, die Whisper als Hinweis bekommt. Eine Zeile pro
    # Eintrag, damit man die Datei auch ohne App lesen und ändern kann.

    def namen_pfad(self, user: str) -> Path:
        return self.root / user / NAMEN

    def read_names(self, user: str) -> list[str]:
        pfad = self.namen_pfad(user)
        if not pfad.exists():
            return []
        return namen_aufraeumen(pfad.read_text(encoding="utf-8").split("\n"))

    def write_names(self, user: str, namen: list[str]) -> list[str]:
        namen = namen_aufraeumen(namen)
        pfad = self.namen_pfad(user)
        pfad.parent.mkdir(parents=True, exist_ok=True)
        tmp = pfad.with_suffix(".tmp")
        tmp.write_text(NAMEN_KOPF + "".join(n + "\n" for n in namen), encoding="utf-8")
        tmp.replace(pfad)
        return namen

    def rel(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def ensure_readme(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        p = self.root / "LIES-MICH-ZUERST.md"
        # Eine ältere, von Hand nicht veränderte Fassung wird aufgefrischt
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() in FRUEHERE_LIES_MICH:
            p.write_text(LIES_MICH, encoding="utf-8")

    # --- Geschichten ---------------------------------------------------------

    def create_story(
        self,
        user: str,
        titel: str,
        passiert: str | None = None,
        frage: str | None = None,
        freigabe: str = "privat",
        kategorie: str | None = None,
        tags: list[str] | None = None,
        gefragt_von: str | None = None,
        freigegeben_fuer: list[dict] | None = None,
    ) -> Path:
        titel = (titel or "").strip() or "Ohne Titel"
        passiert = pruefe_passiert(passiert)
        with self.lock:
            ordner = self._ordner_fuer(user, titel, passiert)
            ordner.mkdir(parents=True)
            sf = StoryFile(
                meta={
                    "id": neue_id(),
                    "titel": titel,
                    "passiert": passiert,
                    "orte": [],
                    "personen": [],
                    "frage": frage,
                    **({"gefragt_von": gefragt_von} if gefragt_von else {}),
                    "kategorie": (kategorie or "").strip() or None,
                    "tags": tags_aufraeumen(tags or []),
                    "freigabe": freigabe,
                    **({"freigegeben_fuer": freigegeben_fuer} if freigegeben_fuer else {}),
                    "erstellt": dt.date.today().isoformat(),
                    "aufnahmen": [],
                },
                body=f"# {titel}\n",
            )
            sf.save(ordner / GESCHICHTE)
        return ordner

    def add_recording(
        self,
        ordner: Path,
        quelle: Path,
        mime: str,
        von: str,
        anzeigename: str,
        heute: dt.date | None = None,
        zusatz: dict | None = None,
    ) -> str:
        """`zusatz` kommt mit in den Eintrag, z. B. bei Gästen Einladung und Zustimmung."""
        heute = heute or dt.date.today()
        basis_mime = (mime or "").split(";")[0].strip().lower()
        endung = ENDUNGEN.get(basis_mime, ".bin")
        typ = "video" if basis_mime.startswith("video/") else "audio"
        with self.lock:
            name = f"{heute.isoformat()}_{slugify(von)}"
            datei = name + endung
            n = 2
            while (ordner / datei).exists():
                datei = f"{name}-{n}{endung}"
                n += 1
            shutil.move(str(quelle), ordner / datei)
            pfad = ordner / GESCHICHTE
            sf = StoryFile.load(pfad)
            eintrag = {
                "datei": datei,
                "von": von,
                "typ": typ,
                "aufgenommen": heute.isoformat(),
                "abschrift": "offen",
                **(zusatz or {}),
            }
            sf.aufnahmen.append(eintrag)
            # Neue Aufnahme, vielleicht neue Menschen und Orte
            sf.meta.pop("ki_personen", None)
            datum = heute.strftime("%d.%m.%Y")
            link = "Video ansehen" if typ == "video" else "Aufnahme anhören"
            sf.add_block(datei, f"{anzeigename} erzählt am {datum}", link)
            sf.save(pfad)
        return datei

    def set_transcript(
        self, ordner: Path, datei: str, segmente: list[dict], sprache: str | None = None
    ) -> None:
        with self.lock:
            pfad = ordner / GESCHICHTE
            sf = StoryFile.load(pfad)
            a = sf.aufnahme(datei)
            if a is None:
                raise KeyError(datei)
            vtt = ordner / (Path(datei).stem + ".vtt")
            vtt.write_text(to_vtt(segmente), encoding="utf-8")
            a["abschrift"] = "fertig"
            if sprache:
                a["sprache"] = sprache
            sf.set_abschrift(datei, absaetze(segmente))
            sf.save(pfad)

    def edit_transcript(self, ordner: Path, datei: str, text: str, heute: dt.date | None = None) -> None:
        """Von Hand korrigierte Abschrift. Die Aufnahme und die .vtt bleiben unverändert."""
        with self.lock:
            pfad = ordner / GESCHICHTE
            sf = StoryFile.load(pfad)
            a = sf.aufnahme(datei)
            if a is None:
                raise KeyError(datei)
            if a.get("abschrift") == "offen":
                raise ValueError("Die Abschrift läuft noch")
            if not sf.ersetze_abschrift(datei, text):
                raise KeyError(datei)
            a["abschrift"] = "fertig"
            a["korrigiert"] = (heute or dt.date.today()).isoformat()
            sf.save(pfad)

    def set_auto_tags(
        self, ordner: Path, kategorie: str | None, tags: list[str], heute: dt.date | None = None
    ) -> None:
        """Vorschläge der KI. Füllt nur leere Felder, was von Hand gesetzt ist, bleibt."""
        with self.lock:
            pfad = ordner / GESCHICHTE
            sf = StoryFile.load(pfad)
            if kategorie and not sf.meta.get("kategorie"):
                sf.meta["kategorie"] = kategorie
            # "Tagebuch" vergibt nur der Mensch, und es zählt nicht als eigene Schlagworte
            neu = [t for t in tags_aufraeumen(tags) if t.lower() != TAGEBUCH.lower()]
            da = tags_aufraeumen(sf.meta.get("tags"))
            if neu and all(t.lower() == TAGEBUCH.lower() for t in da):
                sf.meta["tags"] = tags_aufraeumen(da + neu)
            sf.meta["ki_tags"] = (heute or dt.date.today()).isoformat()
            sf.save(pfad)

    def set_auto_verzeichnis(
        self, ordner: Path, personen: list[str], orte: list[str], heute: dt.date | None = None
    ) -> None:
        """Vorschläge der KI kommen dazu. Vorhandenes und von Hand Entferntes bleibt, wie es ist."""
        with self.lock:
            pfad = ordner / GESCHICHTE
            sf = StoryFile.load(pfad)
            verworfen = sf.meta.get("ki_verworfen") if isinstance(sf.meta.get("ki_verworfen"), dict) else {}
            for k, neu in (("personen", personen), ("orte", orte)):
                da = namen_liste(sf.meta.get(k))
                nein = {n.lower() for n in da + namen_liste(verworfen.get(k))}
                sf.meta[k] = namen_liste(da + [n for n in namen_liste(neu) if n.lower() not in nein])
            sf.meta["ki_personen"] = (heute or dt.date.today()).isoformat()
            sf.save(pfad)

    def mark_transcript_failed(self, ordner: Path, datei: str) -> None:
        with self.lock:
            pfad = ordner / GESCHICHTE
            sf = StoryFile.load(pfad)
            a = sf.aufnahme(datei)
            if a is not None:
                a["abschrift"] = "fehler"
                sf.save(pfad)

    def update_meta(self, ordner: Path, user: str, **felder) -> Path:
        """Ändert Angaben. Ändert sich Titel oder Jahr, zieht der Ordner um."""
        with self.lock:
            pfad = ordner / GESCHICHTE
            sf = StoryFile.load(pfad)
            if "titel" in felder and felder["titel"] is not None:
                titel = felder["titel"].strip() or "Ohne Titel"
                sf.set_titel(titel)
            if "passiert" in felder:
                sf.meta["passiert"] = pruefe_passiert(felder["passiert"])
            for k in ARTEN:
                if k in felder and felder[k] is not None:
                    neu = namen_liste(felder[k])
                    # Von Hand Entferntes soll die KI nicht wieder eintragen
                    weg = [n for n in namen_liste(sf.meta.get(k)) if n.lower() not in {x.lower() for x in neu}]
                    verworfen = sf.meta.get("ki_verworfen") if isinstance(sf.meta.get("ki_verworfen"), dict) else {}
                    liste = [n for n in namen_liste(verworfen.get(k)) if n.lower() not in {x.lower() for x in neu}]
                    if liste + weg:
                        verworfen[k] = namen_liste(liste + weg)
                    else:
                        verworfen.pop(k, None)
                    if verworfen:
                        sf.meta["ki_verworfen"] = verworfen
                    else:
                        sf.meta.pop("ki_verworfen", None)
                    sf.meta[k] = neu
            if "freigabe" in felder and felder["freigabe"]:
                sf.meta["freigabe"] = felder["freigabe"]
                sf.meta.pop("freigegeben_fuer", None)
                if felder.get("freigegeben_fuer"):
                    sf.meta["freigegeben_fuer"] = felder["freigegeben_fuer"]
            if "kategorie" in felder:
                sf.meta["kategorie"] = (felder["kategorie"] or "").strip() or None
            if "tags" in felder and felder["tags"] is not None:
                sf.meta["tags"] = tags_aufraeumen(felder["tags"])
            if felder.get("nur_zuhause") is not None:
                sf.meta.pop("nur_zuhause", None)
                if sf.meta.get("nachfragen_modus") == "aus":
                    sf.meta.pop("nachfragen_modus")
                if felder["nur_zuhause"]:
                    sf.meta["nur_zuhause"] = True
            sf.save(pfad)
            ziel = self._ordner_fuer(user, sf.meta.get("titel", ""), sf.meta.get("passiert"), alt=ordner)
            if ziel != ordner:
                ziel.parent.mkdir(parents=True, exist_ok=True)
                ordner.rename(ziel)
                self._leere_jahre_entfernen(ordner.parent)
            return ziel

    # --- Fotos ---------------------------------------------------------------

    def add_photo(
        self,
        ordner: Path,
        quelle: Path,
        mime: str,
        beschreibung: str = "",
        aufgenommen: str | None = None,
        original: str | None = None,
        heute: dt.date | None = None,
    ) -> str:
        """Legt ein Foto unverändert in den Ordner der Geschichte."""
        basis_mime = (mime or "").split(";")[0].strip().lower()
        endung = FOTO_ENDUNGEN.get(basis_mime)
        if endung is None:
            raise ValueError("Kein unterstütztes Bildformat")
        heute = heute or dt.date.today()
        with self.lock:
            name = f"foto-{heute.isoformat()}"
            stamm = name
            n = 2
            while any(ordner.glob(stamm + ".*")):
                stamm = f"{name}-{n}"
                n += 1
            datei = stamm + endung
            shutil.move(str(quelle), ordner / datei)
            pfad = ordner / GESCHICHTE
            sf = StoryFile.load(pfad)
            eintrag = {"datei": datei, "beschreibung": " ".join(beschreibung.split())[:1000], "hinzugefuegt": heute.isoformat()}
            if aufgenommen:
                eintrag["aufgenommen"] = aufgenommen
            if original:
                eintrag["original"] = Path(original).name[:200]
            liste = fotos_von(sf) + [eintrag]
            sf.meta["fotos"] = liste
            sf.set_fotos_block(liste)
            sf.save(pfad)
        return datei

    def update_photo(self, ordner: Path, datei: str, beschreibung: str) -> None:
        with self.lock:
            pfad = ordner / GESCHICHTE
            sf = StoryFile.load(pfad)
            liste = fotos_von(sf)
            for f in liste:
                if f.get("datei") == datei:
                    f["beschreibung"] = " ".join(beschreibung.split())[:1000]
                    sf.meta["fotos"] = liste
                    sf.set_fotos_block(liste)
                    sf.save(pfad)
                    return
            raise KeyError(datei)

    def remove_photo(self, ordner: Path, user: str, datei: str) -> Path:
        """Nimmt ein Foto aus der Geschichte. Gelöscht wird nichts: es landet im Papierkorb."""
        with self.lock:
            pfad = ordner / GESCHICHTE
            sf = StoryFile.load(pfad)
            liste = fotos_von(sf)
            rest = [f for f in liste if f.get("datei") != datei]
            if len(rest) == len(liste) or "/" in datei:
                raise KeyError(datei)
            korb = self.root / user / PAPIERKORB
            korb.mkdir(parents=True, exist_ok=True)
            ziel = korb / f"{sf.meta.get('id')}_{datei}"
            if (ordner / datei).exists():
                shutil.move(str(ordner / datei), ziel)
            if rest:
                sf.meta["fotos"] = rest
            else:
                sf.meta.pop("fotos", None)
            sf.set_fotos_block(rest)
            sf.save(pfad)
            return ziel

    # --- Archivieren und Löschen -----------------------------------------------
    # Gelöscht wird in zwei Schritten: erst zieht der Ordner nach <nutzer>/archiviert/ um,
    # endgültig weg ist er nur nach endgueltig_loeschen().

    def archivieren(self, ordner: Path, user: str, heute: dt.date | None = None) -> Path:
        with self.lock:
            sf = self.ensure_id(ordner, StoryFile.load(ordner / GESCHICHTE))
            basis = self.root / user / ARCHIVIERT
            basis.mkdir(parents=True, exist_ok=True)
            name = f"{ordner.name}_{slugify(str(sf.meta['id']))}"
            ziel = basis / name
            n = 2
            while ziel.exists():
                ziel = basis / f"{name}-{n}"
                n += 1
            ordner.rename(ziel)
            self._leere_jahre_entfernen(ordner.parent)
            sf.meta["archiviert"] = (heute or dt.date.today()).isoformat()
            sf.save(ziel / GESCHICHTE)
            return ziel

    def archivierte(self, user: str) -> list[tuple[Path, StoryFile]]:
        """Die zuletzt archivierten zuerst."""
        liste = []
        for md in sorted((self.root / user / ARCHIVIERT).glob(f"*/{GESCHICHTE}")):
            try:
                sf = StoryFile.load(md)
            except Exception:
                continue
            if sf.meta.get("id"):
                liste.append((md.parent, sf))
        return sorted(liste, key=lambda x: str(x[1].meta.get("archiviert") or ""), reverse=True)

    def finde_archivierte(self, user: str, gid: str) -> tuple[Path, StoryFile]:
        for ordner, sf in self.archivierte(user):
            if str(sf.meta["id"]) == gid:
                return ordner, sf
        raise KeyError(gid)

    def wiederherstellen(self, user: str, gid: str) -> Path:
        with self.lock:
            ordner, sf = self.finde_archivierte(user, gid)
            ziel = self._ordner_fuer(user, sf.meta.get("titel") or "", sf.meta.get("passiert"))
            ziel.parent.mkdir(parents=True, exist_ok=True)
            ordner.rename(ziel)
            sf.meta.pop("archiviert", None)
            sf.save(ziel / GESCHICHTE)
            return ziel

    def endgueltig_loeschen(self, user: str, gid: str) -> None:
        """Löscht eine archivierte Geschichte samt ihren Fotos im Papierkorb. Nicht umkehrbar."""
        with self.lock:
            ordner, _ = self.finde_archivierte(user, gid)
            shutil.rmtree(ordner)
            korb = self.root / user / PAPIERKORB
            if korb.is_dir():
                for p in korb.iterdir():
                    if p.is_file() and p.name.startswith(f"{gid}_"):
                        p.unlink()

    def _leere_jahre_entfernen(self, jahr_dir: Path) -> None:
        try:
            jahr_dir.rmdir()
        except OSError:
            pass

    def iter_stories(self) -> Iterator[tuple[str, Path, StoryFile]]:
        """Alle Geschichten aller Nutzer: (nutzer, ordner, datei)."""
        if not self.root.exists():
            return
        for user_dir in sorted(p for p in self.root.iterdir() if p.is_dir() and not p.name.startswith(".")):
            g = user_dir / "geschichten"
            if not g.is_dir():
                continue
            for md in sorted(g.glob(f"*/*/{GESCHICHTE}")):
                try:
                    sf = StoryFile.load(md)
                except Exception:
                    continue
                yield user_dir.name, md.parent, sf

    def ensure_id(self, ordner: Path, sf: StoryFile) -> StoryFile:
        """Von Hand angelegte Geschichten bekommen beim Einlesen eine id."""
        if not sf.meta.get("id"):
            with self.lock:
                sf.meta["id"] = neue_id()
                sf.save(ordner / GESCHICHTE)
        return sf


# --- Abschrift ---------------------------------------------------------------


def _zeit(s: float) -> str:
    ms = int(round(max(s, 0) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    sek, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{sek:02d}.{ms:03d}"


def to_vtt(segmente: list[dict]) -> str:
    teile = ["WEBVTT", ""]
    for i, s in enumerate(segmente, 1):
        text = str(s.get("text", "")).strip()
        if not text:
            continue
        teile += [str(i), f"{_zeit(float(s['start']))} --> {_zeit(float(s['end']))}", text, ""]
    return "\n".join(teile)


def absaetze(segmente: list[dict], pause: float = 2.0, max_zeichen: int = 600) -> str:
    """Fügt Segmente zu lesbaren Absätzen zusammen: neuer Absatz bei Pausen."""
    absaetze_: list[str] = []
    aktuell: list[str] = []
    ende = None
    for s in segmente:
        text = str(s.get("text", "")).strip()
        if not text:
            continue
        laenge = sum(len(t) for t in aktuell)
        if aktuell and ((ende is not None and float(s["start"]) - ende >= pause) or laenge > max_zeichen):
            absaetze_.append(" ".join(aktuell))
            aktuell = []
        aktuell.append(text)
        ende = float(s["end"])
    if aktuell:
        absaetze_.append(" ".join(aktuell))
    return "\n\n".join(absaetze_)
