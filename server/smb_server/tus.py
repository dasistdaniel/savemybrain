"""Fortsetzbarer Upload nach dem tus-Protokoll 1.0 (Kern + Erweiterung "creation").

Der Browser lädt große Videos in Stücken hoch. Bricht die Verbindung ab, fragt er
mit HEAD nach, wie viel schon da ist, und macht dort weiter.
"""

from __future__ import annotations

import base64
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from .db import DB

VERSION = "1.0.0"


def _metadaten(kopf: str | None) -> dict[str, str]:
    werte: dict[str, str] = {}
    for teil in (kopf or "").split(","):
        teil = teil.strip()
        if not teil:
            continue
        schluessel, _, wert = teil.partition(" ")
        try:
            werte[schluessel] = base64.b64decode(wert).decode() if wert else ""
        except Exception:
            raise HTTPException(400, "Upload-Metadata ungültig")
    return werte


def upload_pfad(daten: Path, upload_id: str) -> Path:
    return daten / "uploads" / f"{upload_id}.part"


def router(db: DB, daten: Path, max_groesse: int, aktueller_user) -> APIRouter:
    """`aktueller_user` liefert (Nutzer, Einladungs-ID oder None): Gäste mit
    Einladungslink dürfen hochladen, sehen aber nur ihre eigenen Uploads."""
    r = APIRouter(prefix="/api/uploads")
    (daten / "uploads").mkdir(parents=True, exist_ok=True)

    def kopf(extra: dict | None = None) -> dict:
        h = {"Tus-Resumable": VERSION, "Cache-Control": "no-store"}
        h.update(extra or {})
        return h

    def eigener(upload_id: str, wer: tuple[str, int | None]):
        user, einladung = wer
        row = db.one("SELECT * FROM uploads WHERE id=? AND user=?", upload_id, user)
        if row is not None and einladung is not None and row["einladung_id"] != einladung:
            row = None
        if row is None:
            raise HTTPException(404, headers=kopf())
        return row

    @r.options("")
    @r.options("/{upload_id}")
    def optionen(upload_id: str | None = None):
        return Response(
            status_code=204,
            headers=kopf({"Tus-Version": VERSION, "Tus-Extension": "creation", "Tus-Max-Size": str(max_groesse)}),
        )

    @r.post("")
    def anlegen(request: Request, wer: tuple = Depends(aktueller_user)):
        try:
            laenge = int(request.headers.get("Upload-Length", ""))
        except ValueError:
            raise HTTPException(400, "Upload-Length fehlt", headers=kopf())
        if laenge <= 0 or laenge > max_groesse:
            raise HTTPException(413, "Datei zu groß", headers=kopf())
        meta = _metadaten(request.headers.get("Upload-Metadata"))
        upload_id = secrets.token_hex(16)
        upload_pfad(daten, upload_id).touch()
        db.run(
            "INSERT INTO uploads (id, user, laenge, mime, dateiname, einladung_id) VALUES (?,?,?,?,?,?)",
            upload_id,
            wer[0],
            laenge,
            meta.get("filetype"),
            meta.get("filename"),
            wer[1],
        )
        return Response(status_code=201, headers=kopf({"Location": f"/api/uploads/{upload_id}", "Upload-Offset": "0"}))

    @r.head("/{upload_id}")
    def stand(upload_id: str, wer: tuple = Depends(aktueller_user)):
        row = eigener(upload_id, wer)
        return Response(
            status_code=200,
            headers=kopf({"Upload-Offset": str(row["offset"]), "Upload-Length": str(row["laenge"])}),
        )

    @r.patch("/{upload_id}")
    async def anhaengen(upload_id: str, request: Request, wer: tuple = Depends(aktueller_user)):
        row = eigener(upload_id, wer)
        if request.headers.get("Content-Type") != "application/offset+octet-stream":
            raise HTTPException(415, headers=kopf())
        try:
            offset = int(request.headers.get("Upload-Offset", ""))
        except ValueError:
            raise HTTPException(400, headers=kopf())
        if offset != row["offset"]:
            raise HTTPException(409, "Upload-Offset passt nicht", headers=kopf())
        pfad = upload_pfad(daten, upload_id)
        geschrieben = 0
        with pfad.open("r+b") as f:
            f.seek(offset)
            f.truncate()
            try:
                async for stueck in request.stream():
                    if offset + geschrieben + len(stueck) > row["laenge"]:
                        raise HTTPException(413, headers=kopf())
                    f.write(stueck)
                    geschrieben += len(stueck)
            finally:
                f.flush()
                db.run("UPDATE uploads SET offset=? WHERE id=?", offset + geschrieben, upload_id)
        return Response(status_code=204, headers=kopf({"Upload-Offset": str(offset + geschrieben)}))

    return r
