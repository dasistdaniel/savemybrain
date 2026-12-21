# SaveMyBrain

*[English version](README.en.md)*

Man nimmt sich immer vor, die alten Geschichten mal aufzuschreiben, und macht es dann nie.
SaveMyBrain stellt dir jeden Tag eine Frage, etwa zu deiner Kindheit, und du antwortest einfach per
Sprache oder Video. Die App schreibt es ab und sortiert es nach Jahren, Menschen und Orten.

Deine Familie kann lesen und anhören, was du freigibst, und dir selbst Fragen stellen. Manches kannst
du auch erst für die Zeit nach deinem Tod freigeben. Und deine Kinder haben später nicht nur den Text,
sondern auch deine Stimme.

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

Am PC sieht das so aus:

<img src="docs/bilder/pc.png" alt="Eine Geschichte am PC: links Foto und Text, rechts Schlagworte und Freigabe">

## Installieren

Du brauchst einen Rechner mit Docker und Docker Compose (ab 2.24), 64 Bit, Intel oder AMD. Fertige
Images für ARM gibt es noch nicht. Eine NVIDIA-Grafikkarte hilft, ist aber nicht nötig.

**1. Zwei Dateien holen und starten**

```sh
mkdir savemybrain && cd savemybrain
curl -fL https://raw.githubusercontent.com/dasistdaniel/savemybrain/main/compose.yaml -o compose.yaml
curl -fL https://raw.githubusercontent.com/dasistdaniel/savemybrain/main/.env.example -o .env
docker compose up -d
```

Der erste Start dauert: Docker lädt etwa 7 GB. Danach ist die App da, und im Hintergrund kommen noch
rund 6,5 GB für Whisper und das Sprachmodell. Aufnehmen kannst du schon vorher.

**2. Einrichtungscode ansehen**

```sh
docker compose logs app
```

**3. Im Browser einrichten**

`http://<rechner>:8470` öffnen, den Code eingeben, Name und Passwort festlegen. Fertig. Der Code
verhindert, dass jemand anderes deine frische Installation übernimmt.

Zum Aufnehmen mit dem Handy brauchst du noch [HTTPS](#handy-und-unterwegs).

### Aktualisieren

```sh
docker compose pull
docker compose up -d
```

Deine Daten liegen neben der `compose.yaml` und bleiben dabei unverändert: `archiv/` mit den
Geschichten, `daten/` mit Konto und Datenbank.

### Welcher Rechner reicht?

Grob, für eine Minute Erzählung. Alles läuft im Hintergrund, du musst nicht warten.

| Hardware | Abschrift | Kategorien, Menschen, Orte | Einstellung in der `.env` |
|---|---|---|---|
| NVIDIA-Karte mit 6 GB | ~5 s | ~20 s | siehe unten |
| aktuelle CPU, 8 Kerne | etwa 1 min | einige Minuten | nichts ändern |
| Mini-PC oder NAS | langsam | besser weglassen | `COMPOSE_PROFILES=worker`<br>`SMB_WHISPER_MODELL=small` |

### NVIDIA-Grafikkarte

Das NVIDIA Container Toolkit muss installiert sein. Dann die Zusatzdatei holen:

```sh
curl -fLO https://raw.githubusercontent.com/dasistdaniel/savemybrain/main/compose.gpu.yaml
```

In der `.env` `COMPOSE_FILE=compose.yaml:compose.gpu.yaml` eintragen und `docker compose up -d` ausführen.

### App auf dem NAS, Abschrift auf dem PC

Auf dem NAS wie oben installieren, mit leerem `COMPOSE_PROFILES=`. Auf dem PC dieselben zwei Dateien
holen, dazu `compose.worker.yaml`, und in der `.env` eintragen:

```sh
COMPOSE_FILE=compose.yaml:compose.worker.yaml   # mit Grafikkarte zusätzlich :compose.gpu.yaml
SMB_URL=http://nas:8470
SMB_WORKER_TOKEN=...                            # steht auf dem NAS in daten/worker-token
```

Der PC darf ausgeschaltet sein. Was in der Zwischenzeit aufgenommen wird, schreibt er danach ab. Ohne
Docker geht es auch als systemd-Dienst, siehe `worker/savemybrain-worker.service`.

## Handy und unterwegs

Browser erlauben das Mikrofon nur über HTTPS. Am einfachsten geht das mit
[Tailscale](https://tailscale.com) auf dem Rechner mit der App:

```sh
tailscale serve --bg 8470      # nur für deine eigenen Geräte
tailscale funnel --bg 8470     # auch für Familie und Freunde ohne Tailscale
```

Ein Reverse-Proxy mit Zertifikat geht genauso. Er muss `X-Forwarded-Proto` mitschicken und größere
Uploads erlauben, bei Nginx zum Beispiel `client_max_body_size 50m;`.

Auf dem Handy die Seite öffnen und „Zum Startbildschirm hinzufügen“, dann verhält sie sich wie eine App.
Nach mehreren falschen Passwörtern sperrt sich die Anmeldung für eine Weile.

## Was die App kann

**Familie.** Unter Einstellungen → Familie bekommt jede Person einen eigenen Link, auf Wunsch mit PIN.
Damit kann sie freigegebene Geschichten lesen und anhören und dir Fragen stellen, sonst nichts. Alles ist
privat, bis du es freigibst: für alle oder nur für einzelne Personen. Nach 10 falschen PINs sperrt sich
der Zugang, bis du eine neue vergibst. Fotos sieht die Familie verkleinert und ohne eingebetteten
Aufnahmeort.

**Nachlass.** Unter Einstellungen → Nachlass erstellst du einen Brief zum Ausdrucken, mit 12 Wörtern,
QR-Code und Anleitung. Wer die Wörter eingibt, startet eine Wartezeit von 30 Tagen. Du wirst gewarnt und
kannst jederzeit stoppen. Danach werden die Geschichten sichtbar, die du „erst nach meinem Tod“
freigegeben hast, und wer den Brief hat, kann alles lesen, herunterladen und für die Familie freigeben,
aber nichts ändern oder löschen. Auf dem Server liegt nur eine Prüfsumme der Wörter. Der Brief öffnet die
laufende App; ist der Server abgeschaltet, hilft er nicht.

**Benachrichtigungen.** Nachrichten aufs Handy über [ntfy](https://ntfy.sh) (auch selbst gehostet) oder
jeden Dienst, den [Apprise](https://github.com/caronc/apprise) kennt, zum Beispiel Gotify, Pushover,
Telegram oder E-Mail. Sie nennen höchstens einen Namen, nie den Inhalt.

**Fragenkatalog.** Die mitgelieferten Fragen kannst du in der App ändern, ergänzen, exportieren und
importieren.

**Löschen.** Gelöschte Geschichten kommen erst ins Archiv (Einstellungen → Archiv). Endgültig löschen
lassen sie sich nach 30 Tagen, vorher nur mit Passwort.

## KI und Datenschutz

Abschrift und Einordnung laufen von Haus aus auf deinem Rechner, nichts verlässt das Haus. Beides geht auch
über eine OpenAI-kompatible Schnittstelle (`SMB_ABSCHRIFT_URL` und `SMB_KI_URL` in der `.env`):

| Wofür | im eigenen Netz | Cloud-Dienst (Geschichten verlassen das Haus) |
|---|---|---|
| Abschrift | speaches, faster-whisper-server | OpenAI, Groq |
| Sprachmodell | Ollama, LM Studio, vLLM, llama.cpp | OpenAI, Mistral, Groq |

Was gerade benutzt wird und ob dabei etwas hinausgeht, zeigt die App unter Einstellungen → KI und
Datenschutz. Geschichten mit dem Haken „Nie an ein fremdes Sprachmodell schicken“ bekommt kein fremdes
Sprachmodell, Antworten von Gästen auch nicht. Die Prompts sind auf `qwen3:8b` abgestimmt; andere Modelle
funktionieren, ordnen aber anders ein.

## Sicherung

Wichtig ist der Ordner `archiv/`: regelmäßig woandershin sichern. `deploy/backup.sh` macht das mit restic
auf beliebige Ziele (SFTP, REST-Server, S3) und kann als systemd-Timer laufen; Einstellungen in
`deploy/backup.env.example`. Den restic-Schlüssel auf Papier aufbewahren, ohne ihn sind die Sicherungen
nicht lesbar.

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

Images selbst bauen: in der `.env` `COMPOSE_FILE=compose.yaml:compose.build.yaml`, dann
`docker compose up -d --build`.

Ohne Docker starten: Konfiguration in `dev/server.env` (Variablen in `server/smb_server/config.py`), dann

```sh
set -a; . dev/server.env; set +a; .venv/bin/python -m smb_server
```

## Lizenz

[AGPL-3.0-or-later](LICENSE). Wer eine veränderte Fassung als Dienst für andere betreibt, muss
seine Änderungen veröffentlichen.
