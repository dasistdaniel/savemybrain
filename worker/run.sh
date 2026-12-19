#!/bin/sh
# Startet den Abschreib-Dienst mit den CUDA-Bibliotheken aus den Python-Paketen.
set -eu
cd "$(dirname "$0")/.."
PY=.venv/bin/python
LIBS=$("$PY" -c 'import nvidia.cublas.lib as a, nvidia.cudnn.lib as b; print(list(a.__path__)[0] + ":" + list(b.__path__)[0])')
export LD_LIBRARY_PATH="$LIBS:${LD_LIBRARY_PATH:-}"
exec "$PY" -m smb_worker
