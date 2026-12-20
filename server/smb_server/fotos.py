"""Vorschaubilder und Aufnahmedatum für Fotos.

Die Originale im Archiv bleiben unverändert. Vorschaubilder sind nur ein Zwischenspeicher
unter `daten/vorschau/` und lassen sich jederzeit neu erzeugen.
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

log = logging.getLogger("smb_server")

GROESSEN = (400, 1600)


def exif_datum(pfad: Path) -> str | None:
    """Aufnahmedatum aus den EXIF-Daten als JJJJ-MM-TT, falls vorhanden."""
    try:
        from PIL import Image

        with Image.open(pfad) as bild:
            exif = bild.getexif()
            wert = exif.get_ifd(0x8769).get(36867) or exif.get(306)  # DateTimeOriginal, sonst DateTime
    except Exception:
        return None
    if not isinstance(wert, str) or len(wert) < 10:
        return None
    datum = wert[:10].replace(":", "-")
    jahr = datum[:4]
    return datum if jahr.isdigit() and 1800 < int(jahr) < 2200 and datum[4] == "-" else None


def vorschau(quelle: Path, ziel: Path, groesse: int) -> Path:
    """Verkleinertes JPEG, richtig gedreht. Klappt das nicht (z. B. HEIC), das Original."""
    if ziel.exists() and ziel.stat().st_mtime >= quelle.stat().st_mtime:
        return ziel
    try:
        from PIL import Image, ImageOps

        with Image.open(quelle) as bild:
            bild = ImageOps.exif_transpose(bild)
            bild.thumbnail((groesse, groesse))
            if bild.mode not in ("RGB", "L"):
                bild = bild.convert("RGB")
            ziel.parent.mkdir(parents=True, exist_ok=True)
            tmp = ziel.with_suffix(".tmp")
            bild.save(tmp, "JPEG", quality=82, optimize=True)
            tmp.replace(ziel)
        return ziel
    except Exception as e:
        log.warning("Keine Vorschau für %s: %s", quelle.name, e)
        return quelle


def vorschau_entfernen(basis: Path, gid: str) -> None:
    """Verkleinerte Fotos einer gelöschten Geschichte."""
    ordner = basis / gid
    if ordner.parent == basis and gid not in ("", ".", ".."):
        shutil.rmtree(ordner, ignore_errors=True)
