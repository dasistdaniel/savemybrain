"""Datei- und Ordnernamen: nur Kleinbuchstaben, Ziffern und Bindestriche."""

import re
import unicodedata

_UMLAUTE = str.maketrans(
    {"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"}
)


def slugify(text: str, max_len: int = 60) -> str:
    t = (text or "").translate(_UMLAUTE)
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t).strip("-").lower()
    t = t[:max_len].rstrip("-")
    return t or "ohne-titel"
