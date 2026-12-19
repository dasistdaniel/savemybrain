import base64

import pytest
from fastapi.testclient import TestClient

from smb_server.app import create_app
from smb_server.auth import hash_passwort
from smb_server.config import Settings

PASSWORT = "geheim"
TOKEN = "worker-token"


@pytest.fixture
def settings(tmp_path):
    fragen = tmp_path / "fragen"
    fragen.mkdir()
    (fragen / "01-kindheit.md").write_text(
        "# Kindheit\n\n- Was ist deine früheste Erinnerung?\n- Wie hieß dein erstes Haustier?\n"
    )
    return Settings(
        archiv=tmp_path / "archiv",
        daten=tmp_path / "daten",
        fragen=fragen,
        web=None,
        user="anna",
        anzeigename="Anna",
        passwort_hash=hash_passwort(PASSWORT),
        worker_token=TOKEN,
        cookie_secure=False,
        rescan_sekunden=3600,
    )


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def angemeldet(client):
    r = client.post("/api/anmelden", json={"passwort": PASSWORT})
    assert r.status_code == 200
    return client


@pytest.fixture
def worker_kopf():
    return {"Authorization": f"Bearer {TOKEN}"}


def hochladen(client, inhalt: bytes, mime="audio/webm", stueck=4) -> str:
    meta = f"filetype {base64.b64encode(mime.encode()).decode()},filename {base64.b64encode(b'a.webm').decode()}"
    r = client.post(
        "/api/uploads",
        headers={"Tus-Resumable": "1.0.0", "Upload-Length": str(len(inhalt)), "Upload-Metadata": meta},
    )
    assert r.status_code == 201, r.text
    ort = r.headers["Location"]
    offset = 0
    while offset < len(inhalt):
        teil = inhalt[offset : offset + stueck]
        r = client.patch(
            ort,
            content=teil,
            headers={
                "Tus-Resumable": "1.0.0",
                "Upload-Offset": str(offset),
                "Content-Type": "application/offset+octet-stream",
            },
        )
        assert r.status_code == 204, r.text
        offset = int(r.headers["Upload-Offset"])
    return ort.rsplit("/", 1)[1]
