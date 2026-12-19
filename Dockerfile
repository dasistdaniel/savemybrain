# --- Oberfläche bauen ---------------------------------------------------------
FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json ./
RUN npm install --no-audit --no-fund
COPY web/ ./
RUN npm run build

# --- Server -------------------------------------------------------------------
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml uv.lock ./
COPY shared shared
COPY server server
# Der Abschreib-Dienst läuft auf dem PC, hier reicht seine Projektdatei
COPY worker/pyproject.toml worker/pyproject.toml
RUN mkdir -p worker/smb_worker && touch worker/smb_worker/__init__.py \
    && uv sync --frozen --no-dev --package savemybrain-server

COPY fragen fragen
COPY --from=web /web/dist web

ENV SMB_ARCHIV=/archiv SMB_DATEN=/daten SMB_FRAGEN=/app/fragen SMB_WEB=/app/web
EXPOSE 8000
# Übergibt frisch angelegte daten/ und archiv/ an PUID:PGID und gibt dann die root-Rechte ab
COPY deploy/entrypoint.sh /usr/local/bin/smb-entrypoint
ENV SMB_EIGENE_ORDNER="/daten /archiv"
ENTRYPOINT ["/usr/local/bin/smb-entrypoint"]
CMD ["/app/.venv/bin/python", "-m", "smb_server"]
