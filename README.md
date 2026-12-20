# SaveMyBrain

*[English version](README.en.md)*

Erinnerungsarchiv: Geschichten aus dem eigenen Leben aufnehmen, abschreiben lassen und für die
Familie bewahren. Jeden Tag eine Frage, eine Sprach- oder Videoaufnahme als Antwort; den Rest
macht die App: Abschrift, Einordnung, Menschen und Orte.

Alles läuft bei dir zu Hause. Das Archiv ist ein normaler Ordner mit Markdown-Dateien und den
Originalaufnahmen, lesbar auch ohne die App, auch in 30 Jahren.

<table>
  <tr>
    <td align="center"><img src="docs/bilder/heute.png" width="240" alt="Startseite mit Frage des Tages und Aufnahmeknopf"><br>Jeden Tag eine Frage</td>
    <td align="center"><img src="docs/bilder/geschichte.png" width="240" alt="Eine Geschichte mit Foto, Player und Text"><br>Aufnahme, Abschrift, Fotos</td>
    <td align="center"><img src="docs/bilder/zeitleiste.png" width="240" alt="Zeitleiste mit drei Geschichten"><br>Zeitleiste nach Jahren</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/bilder/menschen-orte.png" width="240" alt="Liste der Menschen aus den Geschichten"><br>Menschen und Orte</td>
    <td align="center"><img src="docs/bilder/fragenkatalog.png" width="240" alt="Fragenkatalog mit Export und Import"><br>Fragenkatalog zum Anpassen</td>
    <td align="center"><img src="docs/bilder/einstellungen-ki.png" width="240" alt="Seite KI und Datenschutz"><br>Sichtbar, ob etwas das Haus verlässt</td>
  </tr>
</table>

## Installieren (ein Rechner)

Voraussetzung: Docker mit Compose. Eine NVIDIA-Grafikkarte ist schön, aber nicht nötig.

```sh
cp .env.example .env          # anschauen, meist passt alles
docker compose up -d
docker compose logs app       # zeigt den Einrichtungscode
```

Dann `http://<rechner>:8470` öffnen, den Einrichtungscode eingeben und Name, Passwort sowie
„für wen du erzählst“ festlegen. Der Code verhindert, dass jemand anderes eine frisch gestartete
Instanz übernimmt.

Es laufen drei Dienste:

| Dienst | Aufgabe | abschalten |
|---|---|---|
| `app` | Oberfläche, Archiv, Anmeldung | – |
| `worker` | Abschrift mit Whisper | `worker` aus `COMPOSE_PROFILES` nehmen |
| `ollama` | Kategorien, Personen und Orte | `ki` aus `COMPOSE_PROFILES` nehmen |

Fehlende Ordner (`archiv/`, `daten/`, `modelle/`, `ollama/`) legt Docker an; sie gehören danach
`PUID:PGID` aus der `.env`. Beim ersten Start lädt der Worker das Whisper-Modell (~1,5 GB) und
das Sprachmodell (~5 GB) herunter.

**Mit NVIDIA-Grafikkarte** (NVIDIA Container Toolkit nötig):

```sh
docker compose -f compose.yaml -f compose.gpu.yaml up -d
```

**Wie schnell?** Grob, für eine Minute Erzählung:

| Hardware | Abschrift (large-v3-turbo) | Einordnung (qwen3:8b) |
|---|---|---|
| NVIDIA-Karte mit 6 GB | ~5 s | ~20 s |
| aktuelle CPU, 8 Kerne | etwa Echtzeit | einige Minuten |
| Mini-PC / NAS (z. B. Pentium J5005) | sehr langsam, `SMB_WHISPER_MODELL=small` nehmen | besser abschalten (`SMB_TAGS=0`) |

Alles läuft im Hintergrund; man muss nicht warten.

**Abschreib-Dienst auf einem anderen Rechner** (z. B. App auf dem NAS, Whisper auf dem PC mit
Grafikkarte): auf dem NAS `COMPOSE_PROFILES=` leer lassen, auf dem PC nur den Worker starten und
`SMB_URL` sowie `SMB_WORKER_TOKEN` setzen (Inhalt von `daten/worker-token` auf dem NAS).
Ohne Docker geht es auch als systemd-Dienst, siehe `worker/savemybrain-worker.service`.

## Andere KI-Anbieter

Abschrift und Sprachmodell müssen nicht auf demselben Rechner laufen. Beide gehen auch über eine
OpenAI-kompatible Schnittstelle, Einstellungen in `.env.example` (`SMB_ABSCHRIFT_URL`, `SMB_KI_URL`):

| Wofür | im eigenen Netz | Cloud-Dienst (Geschichten verlassen das Haus) |
|---|---|---|
| Abschrift | speaches, faster-whisper-server | OpenAI, Groq |
| Sprachmodell | Ollama, LM Studio, vLLM, llama.cpp | OpenAI, Mistral, Groq |

Was gerade benutzt wird und ob dabei etwas hinausgeht, zeigt die App unter
Einstellungen → KI und Datenschutz. Geschichten mit dem Haken „Nie an ein fremdes
Sprachmodell schicken“ bekommt kein fremdes Sprachmodell, Antworten von Gästen auch nicht. Die Prompts sind auf `qwen3:8b` abgestimmt; andere
Modelle funktionieren, ordnen aber anders ein.

## Von unterwegs und fürs Handy

Die Aufnahme im Browser funktioniert auf dem Handy nur über HTTPS. Möglich sind zum Beispiel
Tailscale (`tailscale serve`, für Links an Freunde und Familie `tailscale funnel`) oder ein
Reverse-Proxy mit Zertifikat. Danach in der `.env` `SMB_COOKIE_SECURE=1` setzen. Beim Proxy die
Upload-Grenze hochsetzen (z. B. `client_max_body_size 50m;` bei Nginx).

Nach mehreren falschen Passwörtern sperrt die App die Anmeldung für eine Weile.

## Für die Familie

Unter Einstellungen → Familie bekommt jede Person einen eigenen Link, auf Wunsch mit PIN. Damit kann sie
freigegebene Geschichten lesen und anhören und Fragen stellen, sonst nichts. Alle Geschichten sind
privat, bis du sie freigibst: für alle oder nur für einzelne Personen. Nach 10 falschen PINs sperrt sich der Zugang, bis du eine neue
vergibst. Fotos sieht die Familie verkleinert und ohne eingebetteten Aufnahmeort.

## Nachlass

Unter Einstellungen → Nachlass erstellst du einen Brief zum Ausdrucken, mit 12 Wörtern, QR-Code und
Anleitung. Wer ihn hat, gibt die Wörter ein, dann beginnt eine Wartezeit von 30 Tagen. Du wirst
gewarnt und kannst jederzeit stoppen. Danach werden die Geschichten sichtbar, die du „erst nach
meinem Tod“ freigegeben hast, und wer den Brief hat, kann alles lesen, herunterladen und für die
Familie freigeben, aber nichts ändern oder löschen. Auf dem Server liegt nur eine Prüfsumme der
Wörter. Der Brief öffnet die laufende App; ist der Server abgeschaltet, hilft er nicht.

## Benachrichtigungen

Unter Einstellungen → Benachrichtigungen schickt die App Nachrichten aufs Handy: über
[ntfy](https://ntfy.sh) (auch selbst gehostet) oder jeden Dienst, den
[Apprise](https://github.com/caronc/apprise) kennt, zum Beispiel Gotify, Pushover, Telegram oder
E-Mail. Die Nachrichten nennen höchstens einen Namen, nie den Inhalt.

## Löschen

Löschen verschiebt eine Geschichte erst ins Archiv (Einstellungen → Archiv). Endgültig löschen
lässt sie sich nach 30 Tagen, vorher nur mit Passwort.

## Sicherung

Das Archiv ist der wertvollste Teil: Ordner `archiv/` regelmäßig woandershin sichern.
`deploy/backup.sh` macht das mit restic auf beliebige Ziele (SFTP, REST-Server, S3) und kann
als systemd-Timer laufen; Einstellungen in `deploy/backup.env.example`. Den restic-Schlüssel auf
Papier aufbewahren, ohne ihn sind die Sicherungen nicht lesbar.

## Aufbau

| Ordner | Inhalt |
|---|---|
| `shared/` | Markdown-Format (`geschichte.md`) und Ordnerregeln des Archivs |
| `server/` | FastAPI: Anmeldung, Upload (tus), Index (SQLite), Aufträge für den Abschreib-Dienst |
| `web/` | Svelte-Oberfläche, Web-App fürs Handy |
| `worker/` | Abschreib-Dienst: faster-whisper, Ollama für Kategorien, Personen und Orte |
| `fragen/` | Mitgelieferter Fragenkatalog, eine Datei pro Lebensabschnitt. Eigene Änderungen in der App unter Einstellungen → Fragenkatalog, sie liegen als `fragen.md` im Archiv |
| `deploy/` | Container-Start, Backup-Skript und systemd-Timer |

Die Datenbank ist nur ein Index und wird beim Start und alle 5 Minuten aus den Dateien neu aufgebaut.

## Entwickeln

```sh
uv sync --all-packages --all-extras    # Python 3.12, inkl. faster-whisper
uv run pytest                          # Tests
cd web && deno install && deno run -A npm:vite build
```

Lokal starten: Konfiguration in `dev/server.env` (siehe `.env.example`), dann

```sh
set -a; . dev/server.env; set +a; .venv/bin/python -m smb_server
```

## Lizenz

[AGPL-3.0-or-later](LICENSE). Wer eine veränderte Fassung als Dienst für andere betreibt, muss
seine Änderungen veröffentlichen.
