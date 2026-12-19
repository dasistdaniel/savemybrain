#!/bin/sh
# Nächtliches Backup des Archivs mit restic.
#
# Für jeden Nutzer und jedes Ziel gibt es ein eigenes restic-Repository:
#   <ziel>/<nutzer>
# So öffnet später der Nachlass-Schlüssel eines Nutzers nur sein eigenes Archiv.
#
# Einstellungen in backup.env (siehe backup.env.example).
set -eu

KONFIG="${1:-$(dirname "$0")/../backup.env}"
# shellcheck disable=SC1090
. "$KONFIG"

: "${ARCHIV:?ARCHIV fehlt}"
: "${ZIELE:?ZIELE fehlt}"
: "${RESTIC_PASSWORD_FILE:?RESTIC_PASSWORD_FILE fehlt}"
export RESTIC_PASSWORD_FILE

fehler=0
cd "$ARCHIV"
for nutzer in */; do
    nutzer="${nutzer%/}"
    [ -d "$nutzer/geschichten" ] || continue
    for ziel in $ZIELE; do
        repo="$ziel/$nutzer"
        echo "== $nutzer -> $repo"
        if ! restic -r "$repo" cat config >/dev/null 2>&1; then
            echo "   neues Repository"
            restic -r "$repo" init || { fehler=1; continue; }
        fi
        restic -r "$repo" backup "$nutzer" LIES-MICH-ZUERST.md \
            --host savemybrain --tag nachts --exclude "*.tmp" || fehler=1
        # Am 1. jedes Monats einen Teil der gespeicherten Daten wirklich lesen und prüfen
        if [ "$(date +%d)" = "01" ]; then
            restic -r "$repo" check --read-data-subset=5% || fehler=1
        fi
    done
done

if [ "$fehler" != 0 ] && [ -n "${MELDEN_URL:-}" ]; then
    curl -fsS -X POST -H "Content-Type: application/json" \
        -d '{"title":"SaveMyBrain","message":"Backup fehlgeschlagen, bitte Log prüfen"}' \
        "$MELDEN_URL" >/dev/null || true
fi
exit "$fehler"
