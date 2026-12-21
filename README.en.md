# SaveMyBrain

*[Deutsche Fassung](README.md)*

You always mean to write down the old stories some day, and then you never do. SaveMyBrain asks you
one question a day, about your childhood for example, and you simply answer by voice or video. The app
transcribes it and sorts it by year, people and places.

Your family can read and listen to whatever you share, and ask you questions of their own. Some
stories you can hold back until after your death. And later your children will have not just the text,
but your voice as well.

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

On a desktop screen:

<img src="docs/bilder/pc.png" alt="A story on a desktop screen: photo and text on the left, tags and sharing on the right">

## Install

You need a 64-bit Intel or AMD machine with Docker and Docker Compose (2.24 or newer). There are no ARM
images yet. An NVIDIA GPU helps but is not required.

**1. Get two files and start**

```sh
mkdir savemybrain && cd savemybrain
curl -fL https://raw.githubusercontent.com/dasistdaniel/savemybrain/main/compose.yaml -o compose.yaml
curl -fL https://raw.githubusercontent.com/dasistdaniel/savemybrain/main/.env.example -o .env
docker compose up -d
```

The first start takes a while: Docker downloads about 7 GB. Then the app is up, and another 6.5 GB for
Whisper and the language model follow in the background. You can record before they are done.

**2. Look up the setup code**

```sh
docker compose logs app
```

**3. Set up in the browser**

Open `http://<host>:8470`, enter the code, choose your name and a password. Done. The code makes sure
nobody else can claim your fresh installation.

To record on a phone you also need [HTTPS](#phone-and-remote-access).

### Update

```sh
docker compose pull
docker compose up -d
```

Your data sits next to `compose.yaml` and is left alone: `archiv/` holds the stories, `daten/` the account
and the database.

### Which hardware is enough?

Rough figures for one minute of speech. Everything runs in the background.

| Hardware | Transcription | Categories, people, places | Setting in `.env` |
|---|---|---|---|
| NVIDIA GPU with 6 GB | ~5 s | ~20 s | see below |
| current CPU, 8 cores | about 1 min | several minutes | change nothing |
| mini PC or NAS | slow | better left out | `COMPOSE_PROFILES=worker`<br>`SMB_WHISPER_MODELL=small` |

### NVIDIA GPU

Install the NVIDIA Container Toolkit, then get the extra file:

```sh
curl -fLO https://raw.githubusercontent.com/dasistdaniel/savemybrain/main/compose.gpu.yaml
```

Set `COMPOSE_FILE=compose.yaml:compose.gpu.yaml` in `.env` and run `docker compose up -d`.

### App on a NAS, transcription on a desktop

Install on the NAS as above, with an empty `COMPOSE_PROFILES=`. On the desktop get the same two files plus
`compose.worker.yaml`, and set in `.env`:

```sh
COMPOSE_FILE=compose.yaml:compose.worker.yaml   # with a GPU also :compose.gpu.yaml
SMB_URL=http://nas:8470
SMB_WORKER_TOKEN=...                            # found on the NAS in daten/worker-token
```

The desktop may be switched off; it catches up on new recordings later.

## Phone and remote access

Browsers only allow the microphone over HTTPS. The easiest way is [Tailscale](https://tailscale.com) on the
machine running the app:

```sh
tailscale serve --bg 8470      # your own devices only
tailscale funnel --bg 8470     # also family and friends without Tailscale
```

A reverse proxy with a certificate works too. It has to send `X-Forwarded-Proto` and allow larger uploads,
for Nginx e.g. `client_max_body_size 50m;`.

## What it does

**Family.** Under Einstellungen → Familie every person gets their own link, optionally with a PIN. With it
they can read and listen to the stories you released and send you questions, nothing else. Stories are
private until you release them, to everyone or to selected people. After 10 wrong PINs the access locks
until you set a new one. Photos are shown scaled down, without embedded location.

**Digital legacy.** Under Einstellungen → Nachlass you create a letter to print, with 12 words, a QR code
and instructions. Entering the words starts a 30-day waiting period. You are warned and can stop it at any
time. After that, stories released for "after my death" become visible, and the holder of the letter can
read, download and release everything, but not change or delete anything. The server only stores a hash of
the words. The letter opens the running app; it does not help once the server is gone.

**Notifications.** Push messages via [ntfy](https://ntfy.sh) (self-hosted too) or any service supported by
[Apprise](https://github.com/caronc/apprise), such as Gotify, Pushover, Telegram or email. Messages contain
a name at most, never any content.

**Question catalogue.** Edit, extend, export and import the questions in the app.

**Deleting.** Deleted stories move to an archive first (Einstellungen → Archiv). They can be deleted for
good after 30 days, or earlier with your password.

## AI and privacy

By default transcription and categorisation run on your own machine and nothing leaves your home. Both also
work through an OpenAI-compatible API (`SMB_ABSCHRIFT_URL` and `SMB_KI_URL` in `.env`): speaches, LM Studio,
vLLM or llama.cpp at home, or cloud services such as OpenAI, Mistral or Groq. With a cloud service your
stories leave your home; the app shows this under Einstellungen → KI und Datenschutz. Stories marked “Nie an
ein fremdes Sprachmodell schicken” and answers from guests are never sent to an external language model.

## Backup

The `archiv/` folder is what matters. `deploy/backup.sh` backs it up with restic to any target.

## License

[AGPL-3.0-or-later](LICENSE). If you run a modified version as a service for others, you have to
publish your changes.
