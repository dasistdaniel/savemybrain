# Abschreib-Dienst (Whisper + optional Sprachmodell über Ollama).
# Ein Image für CPU und NVIDIA-Grafikkarte: die CUDA-Bibliotheken kommen aus pip
# und werden nur genutzt, wenn der Container eine Grafikkarte sieht (compose.gpu.yaml).
# Gebaut wird aus dem Projektordner:  docker build -f worker/Dockerfile .
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml uv.lock ./
# Nur die Projektdateien der anderen Pakete, damit uv den Arbeitsbereich auflösen kann
COPY shared/pyproject.toml shared/pyproject.toml
COPY server/pyproject.toml server/pyproject.toml
COPY worker/pyproject.toml worker/pyproject.toml
RUN mkdir -p shared/smb_shared server/smb_server worker/smb_worker \
    && touch shared/smb_shared/__init__.py server/smb_server/__init__.py worker/smb_worker/__init__.py \
    && uv sync --frozen --no-dev --package savemybrain-worker --extra gpu

COPY worker worker

# Heruntergeladene Whisper-Modelle bleiben im Volume (sonst bei jedem Neustart neu)
ENV HF_HOME=/modelle SMB_URL=http://app:8000 SMB_WORKER_TOKEN_DATEI=/daten/worker-token
COPY deploy/entrypoint.sh /usr/local/bin/smb-entrypoint
ENV SMB_EIGENE_ORDNER="/modelle"
ENTRYPOINT ["/usr/local/bin/smb-entrypoint"]
CMD ["/app/worker/run.sh"]
