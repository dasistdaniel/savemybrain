"""Baut den SQLite-Index aus den Markdown-Dateien und legt fehlende Aufträge an."""

from __future__ import annotations

import json
from pathlib import Path

from smb_shared import Archive, StoryFile
from smb_shared.archive import GESCHICHTE, fotos_von, freigegeben_fuer, tags_aufraeumen
from smb_shared.verzeichnis import namen_liste

from . import suche
from .db import DB


def index_story(db: DB, archiv: Archive, user: str, ordner: Path, sf: StoryFile | None = None) -> str:
    sf = sf or StoryFile.load(ordner / GESCHICHTE)
    sf = archiv.ensure_id(ordner, sf)
    m = sf.meta
    gid = str(m["id"])
    aufnahmen = [a for a in sf.aufnahmen if isinstance(a, dict) and a.get("datei")]
    with db.conn() as c:
        c.execute("BEGIN")
        c.execute(
            """INSERT INTO geschichten (id, user, pfad, titel, passiert, frage, kategorie, tags,
                 titelbild, personen, orte, freigabe, freigegeben_fuer, erstellt, n_aufnahmen, suchfelder, mtime)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET user=excluded.user, pfad=excluded.pfad, titel=excluded.titel,
                 passiert=excluded.passiert, frage=excluded.frage, kategorie=excluded.kategorie, tags=excluded.tags,
                 titelbild=excluded.titelbild, personen=excluded.personen, orte=excluded.orte, freigabe=excluded.freigabe,
                 freigegeben_fuer=excluded.freigegeben_fuer, erstellt=excluded.erstellt, n_aufnahmen=excluded.n_aufnahmen,
                 suchfelder=excluded.suchfelder,
                 mtime=excluded.mtime""",
            (
                gid,
                user,
                archiv.rel(ordner),
                str(m.get("titel") or "Ohne Titel"),
                m.get("passiert"),
                m.get("frage"),
                m.get("kategorie") or None,
                json.dumps(tags_aufraeumen(m.get("tags")), ensure_ascii=False),
                next((f["datei"] for f in fotos_von(sf)), None),
                json.dumps(namen_liste(m.get("personen")), ensure_ascii=False),
                json.dumps(namen_liste(m.get("orte")), ensure_ascii=False),
                m.get("freigabe") or "privat",
                json.dumps(freigegeben_fuer(m)),
                m.get("erstellt"),
                len(aufnahmen),
                json.dumps(suche.felder(sf), ensure_ascii=False),
                (ordner / GESCHICHTE).stat().st_mtime,
            ),
        )
        c.execute("DELETE FROM aufnahmen WHERE geschichte_id=?", (gid,))
        for a in aufnahmen:
            c.execute(
                "INSERT OR REPLACE INTO aufnahmen VALUES (?,?,?,?,?,?)",
                (gid, a["datei"], a.get("typ"), a.get("von"), a.get("aufgenommen"), a.get("abschrift") or "offen"),
            )
            if (a.get("abschrift") or "offen") == "offen" and (ordner / a["datei"]).exists():
                # Steht in der Datei wieder "offen" (z. B. "Erneut versuchen"), startet der Auftrag neu
                c.execute(
                    """INSERT INTO auftraege (art, geschichte_id, datei) VALUES ('abschrift', ?, ?)
                       ON CONFLICT(art, geschichte_id, datei) DO UPDATE
                       SET status='offen', versuche=0, nicht_vor=NULL, fehler=NULL
                       WHERE auftraege.status IN ('fehler', 'fertig')""",
                    (gid, a["datei"]),
                )
        # Sind alle Aufnahmen abgeschrieben, ordnet die KI die Geschichte einmal ein
        alle_fertig = bool(aufnahmen) and all(a.get("abschrift") == "fertig" for a in aufnahmen)
        if alle_fertig and not m.get("ki_tags"):
            c.execute(
                "INSERT INTO auftraege (art, geschichte_id, datei) VALUES ('tags', ?, '') "
                "ON CONFLICT(art, geschichte_id, datei) DO NOTHING",
                (gid,),
            )
        # ... erkennt Personen und Orte; nach jeder neuen Aufnahme fehlt "ki_personen" wieder
        if alle_fertig and not m.get("ki_personen"):
            c.execute(
                """INSERT INTO auftraege (art, geschichte_id, datei) VALUES ('personen', ?, '')
                   ON CONFLICT(art, geschichte_id, datei) DO UPDATE
                   SET status='offen', versuche=0, nicht_vor=NULL, fehler=NULL WHERE auftraege.status='fertig'""",
                (gid,),
            )
        c.execute("COMMIT")
    return gid


def aus_index_entfernen(db: DB, gid: str) -> None:
    """Geschichte archiviert. Auch ihre Aufträge: kommt sie zurück, legt index_story fehlende neu an."""
    with db.conn() as c:
        c.execute("BEGIN")
        c.execute("DELETE FROM geschichten WHERE id=?", (gid,))
        c.execute("DELETE FROM aufnahmen WHERE geschichte_id=?", (gid,))
        c.execute("DELETE FROM auftraege WHERE geschichte_id=?", (gid,))
        c.execute("COMMIT")


def reindex_all(db: DB, archiv: Archive) -> int:
    gesehen: list[str] = []
    for user, ordner, sf in archiv.iter_stories():
        try:
            gesehen.append(index_story(db, archiv, user, ordner, sf))
        except Exception:
            continue
    with db.conn() as c:
        c.execute("BEGIN")
        c.execute("CREATE TEMP TABLE IF NOT EXISTS gesehen (id TEXT PRIMARY KEY)")
        c.execute("DELETE FROM gesehen")
        c.executemany("INSERT OR IGNORE INTO gesehen VALUES (?)", [(g,) for g in gesehen])
        c.execute("DELETE FROM geschichten WHERE id NOT IN (SELECT id FROM gesehen)")
        c.execute("DELETE FROM aufnahmen WHERE geschichte_id NOT IN (SELECT id FROM gesehen)")
        c.execute("DELETE FROM auftraege WHERE status='offen' AND geschichte_id NOT IN (SELECT id FROM gesehen)")
        c.execute("COMMIT")
    return len(gesehen)
