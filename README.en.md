# SaveMyBrain

*[Deutsche Fassung](README.md)*

A self-hosted memory archive: record stories from your own life, have them transcribed, and keep
them for your family. Every day there is one question; you answer with a voice or video recording.
The app does the rest: transcription, categories, people and places.

Everything runs at home. The archive is a plain folder of Markdown files plus the original
recordings, readable without the app, still readable in 30 years.

> **Language:** the user interface, the question catalogue and the AI prompts are currently
> **German only**. Translations are welcome.

<table>
  <tr>
    <td align="center"><img src="docs/bilder/heute.png" width="240" alt="Start page with question and record button"><br>One question a day</td>
    <td align="center"><img src="docs/bilder/geschichte.png" width="240" alt="A story with photo, player and text"><br>Recording, transcript, photos</td>
    <td align="center"><img src="docs/bilder/zeitleiste.png" width="240" alt="Timeline with three stories"><br>Timeline by year</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/bilder/menschen-orte.png" width="240" alt="List of people from the stories"><br>People and places</td>
    <td align="center"><img src="docs/bilder/fragenkatalog.png" width="240" alt="Question catalogue with export and import"><br>Editable question catalogue</td>
    <td align="center"><img src="docs/bilder/einstellungen-ki.png" width="240" alt="AI and privacy page"><br>Shows whether data leaves home</td>
  </tr>
</table>

## Install (one machine)

Requirements: Docker with Compose. An NVIDIA GPU is nice to have, not required.

```sh
cp .env.example .env          # have a look, defaults usually fit
docker compose up -d
docker compose logs app       # shows the setup code
```

Open `http://<host>:8470`, enter the setup code and choose your name, a password and who you are
telling your stories for. The setup code makes sure nobody else can claim a freshly started instance.

| Service | Purpose | disable |
|---|---|---|
| `app` | web UI, archive, login | – |
| `worker` | transcription with Whisper | remove `worker` from `COMPOSE_PROFILES` |
| `ollama` | categories, people and places | remove `ki` from `COMPOSE_PROFILES` |

With an NVIDIA GPU (NVIDIA Container Toolkit required):

```sh
docker compose -f compose.yaml -f compose.gpu.yaml up -d
```

On first start the worker downloads the Whisper model (~1.5 GB) and the language model (~5 GB).
Rough speed for one minute of speech: ~5 s transcription and ~20 s for categories, people and places on a
6 GB GPU; on a CPU transcription takes about real time and the language model several minutes.
On a small NAS, use `SMB_WHISPER_MODELL=small` and switch the language model off (`SMB_TAGS=0`).

The worker can also run on a different machine (e.g. app on a NAS, Whisper on a desktop with a GPU):
set `SMB_URL` and `SMB_WORKER_TOKEN` (content of `daten/worker-token`) there.

## Other AI providers

Transcription and the language model also work through an OpenAI-compatible API
(`SMB_ABSCHRIFT_URL`, `SMB_KI_URL`, see `.env.example`): speaches, LM Studio, vLLM, llama.cpp at
home, or cloud services such as OpenAI, Mistral or Groq. With a cloud service your stories leave
your home; the app shows this under Einstellungen → KI und Datenschutz, and stories marked
“Nie an ein fremdes Sprachmodell schicken” (and answers from guests) are never sent to an external language model.

## Phone access and HTTPS

Recording in the browser needs HTTPS on phones, e.g. via Tailscale (`tailscale serve`, or
`tailscale funnel` for invitation links to friends) or a reverse proxy with a certificate.
Then set `SMB_COOKIE_SECURE=1`.

## Family access

Under Einstellungen → Familie every person gets their own link, optionally with a PIN. With it they can read and
listen to the stories you released and send you questions, nothing else. Stories are private until
you release them, to everyone or to selected people. After 10 wrong PINs the access locks until you set a new one. Photos are shown
scaled down, without embedded location.

## Digital legacy

Under Einstellungen → Nachlass you create a letter to print, with 12 words, a QR code and instructions.
Whoever has it enters the words, which starts a 30-day waiting period. You are notified and can stop it
at any time. After that, stories released for "after my death" become visible, and the holder of the
letter can read, download and release everything, but not change or delete anything. The server only
stores a hash of the words. The letter opens the running app; it does not help once the server is gone.

## Notifications

Under Einstellungen → Benachrichtigungen the app can send push messages via [ntfy](https://ntfy.sh)
(self-hosted too) or any service supported by [Apprise](https://github.com/caronc/apprise), such as
Gotify, Pushover, Telegram or email. Messages contain a name at most, never any content.

## Deleting

Deleting a story moves it to an archive first (Einstellungen → Archiv). It can be deleted for good
after 30 days, or earlier with your password.

## Backup

The `archiv/` folder is what matters. `deploy/backup.sh` backs it up with restic to any target.

## License

[AGPL-3.0-or-later](LICENSE). If you run a modified version as a service for others, you have to
publish your changes.
