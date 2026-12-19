#!/bin/sh
# Startet als root, übergibt frisch angelegte Ordner an PUID:PGID und läuft dann ohne root-Rechte weiter.
#
# Docker legt fehlende Ordner aus compose.yaml (daten/, archiv/, ...) als root an; die App dürfte
# dort sonst nicht schreiben. Geändert wird nur der Ordner selbst und nur, wenn er root gehört:
# bestehende Archive und ihre Inhalte werden nie angefasst.
set -eu
uid="${PUID:-1000}"
gid="${PGID:-1000}"
if [ "$(id -u)" = 0 ]; then
    for d in ${SMB_EIGENE_ORDNER:-}; do
        if [ -d "$d" ] && [ "$(stat -c %u "$d")" = 0 ] && [ "$uid" != 0 ]; then
            chown "$uid:$gid" "$d"
        fi
    done
    exec setpriv --reuid="$uid" --regid="$gid" --clear-groups "$@"
fi
exec "$@"
