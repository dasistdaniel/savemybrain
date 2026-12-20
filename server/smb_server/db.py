"""SQLite: nur Index und Arbeitsdaten. Die Wahrheit liegt in den Markdown-Dateien."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS geschichten (
    id TEXT PRIMARY KEY,
    user TEXT NOT NULL,
    pfad TEXT NOT NULL,
    titel TEXT NOT NULL,
    passiert TEXT,
    frage TEXT,
    kategorie TEXT,
    tags TEXT NOT NULL DEFAULT '[]',
    titelbild TEXT,
    personen TEXT NOT NULL DEFAULT '[]',
    orte TEXT NOT NULL DEFAULT '[]',
    freigabe TEXT,
    freigegeben_fuer TEXT NOT NULL DEFAULT '[]',
    erstellt TEXT,
    n_aufnahmen INTEGER NOT NULL DEFAULT 0,
    suchfelder TEXT NOT NULL DEFAULT '[]',
    mtime REAL
);
CREATE TABLE IF NOT EXISTS aufnahmen (
    geschichte_id TEXT NOT NULL,
    datei TEXT NOT NULL,
    typ TEXT,
    von TEXT,
    aufgenommen TEXT,
    abschrift TEXT,
    PRIMARY KEY (geschichte_id, datei)
);
CREATE TABLE IF NOT EXISTS auftraege (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    art TEXT NOT NULL,
    geschichte_id TEXT NOT NULL,
    datei TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'offen',
    versuche INTEGER NOT NULL DEFAULT 0,
    geholt_am REAL,
    nicht_vor REAL,
    fehler TEXT,
    erstellt REAL NOT NULL DEFAULT (unixepoch()),
    UNIQUE (art, geschichte_id, datei)
);
CREATE TABLE IF NOT EXISTS sitzungen (
    token_hash TEXT PRIMARY KEY,
    user TEXT NOT NULL,
    ablauf REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS einladungen (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user TEXT NOT NULL,
    token TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    frage TEXT NOT NULL,
    geschichte_id TEXT,
    erstellt REAL NOT NULL DEFAULT (unixepoch()),
    gueltig_bis REAL NOT NULL,
    widerrufen INTEGER NOT NULL DEFAULT 0,
    antworten INTEGER NOT NULL DEFAULT 0,
    zuletzt REAL
);
CREATE TABLE IF NOT EXISTS familienzugaenge (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user TEXT NOT NULL,
    token TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    pin_hash TEXT NOT NULL,
    erstellt REAL NOT NULL DEFAULT (unixepoch()),
    zuletzt REAL,
    fehlversuche INTEGER NOT NULL DEFAULT 0,
    entfernt INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS familiensitzungen (
    token_hash TEXT PRIMARY KEY,
    zugang_id INTEGER NOT NULL,
    ablauf REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS familienfragen (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user TEXT NOT NULL,
    zugang_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    text TEXT NOT NULL,
    erstellt REAL NOT NULL DEFAULT (unixepoch()),
    status TEXT NOT NULL DEFAULT 'offen',
    geschichte_id TEXT
);
CREATE TABLE IF NOT EXISTS push_ziele (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user TEXT NOT NULL,
    adresse TEXT NOT NULL,
    alles INTEGER NOT NULL DEFAULT 1,
    fehler INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS nachlass (
    user TEXT PRIMARY KEY,
    code_hash TEXT NOT NULL,
    erstellt REAL NOT NULL,
    warte_tage INTEGER NOT NULL,
    ausgeloest REAL,
    gemeldet REAL,
    ende_gemeldet INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS nachlasssitzungen (
    token_hash TEXT PRIMARY KEY,
    user TEXT NOT NULL,
    ablauf REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS uploads (
    id TEXT PRIMARY KEY,
    user TEXT NOT NULL,
    laenge INTEGER NOT NULL,
    offset INTEGER NOT NULL DEFAULT 0,
    mime TEXT,
    dateiname TEXT,
    erstellt REAL NOT NULL DEFAULT (unixepoch()),
    einladung_id INTEGER
);
"""


NACHGERUESTET = {
    "geschichten": [
        ("kategorie", "TEXT"),
        ("tags", "TEXT NOT NULL DEFAULT '[]'"),
        ("titelbild", "TEXT"),
        ("personen", "TEXT NOT NULL DEFAULT '[]'"),
        ("orte", "TEXT NOT NULL DEFAULT '[]'"),
        ("suchfelder", "TEXT NOT NULL DEFAULT '[]'"),
        ("freigegeben_fuer", "TEXT NOT NULL DEFAULT '[]'"),
    ],
    # Upload über einen Einladungslink statt einer Sitzung
    "uploads": [("einladung_id", "INTEGER")],
}


class DB:
    def __init__(self, pfad: Path):
        self.pfad = pfad
        pfad.parent.mkdir(parents=True, exist_ok=True)
        with self.conn() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)
            # Spalten, die später dazukamen, in bestehenden Datenbanken nachrüsten
            for tabelle, spalten in NACHGERUESTET.items():
                da = {r["name"] for r in c.execute(f"PRAGMA table_info({tabelle})")}
                for name, art in spalten:
                    if name not in da:
                        c.execute(f"ALTER TABLE {tabelle} ADD COLUMN {name} {art}")
            # Nachfragen der KI gibt es seit 0.3.0 nicht mehr; offene Aufträge dafür holt niemand ab
            c.execute("DELETE FROM auftraege WHERE art='nachfragen'")

    @contextmanager
    def conn(self) -> Iterator[sqlite3.Connection]:
        c = sqlite3.connect(self.pfad, timeout=30, isolation_level=None)
        c.row_factory = sqlite3.Row
        try:
            yield c
        except BaseException:
            if c.in_transaction:
                c.execute("ROLLBACK")
            raise
        finally:
            c.close()

    def one(self, sql: str, *args) -> sqlite3.Row | None:
        with self.conn() as c:
            return c.execute(sql, args).fetchone()

    def all(self, sql: str, *args) -> list[sqlite3.Row]:
        with self.conn() as c:
            return c.execute(sql, args).fetchall()

    def run(self, sql: str, *args) -> sqlite3.Cursor:
        with self.conn() as c:
            return c.execute(sql, args)
