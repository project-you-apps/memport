# Memport — Air Traffic Control Workbench Container
# Lightweight Python 3.13 slim image (~150 MB) designed to pair with Membot via docker-compose.yml.

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /opt/memport/app

COPY requirements-optional.txt ./
RUN pip install --no-compile -r requirements-optional.txt

COPY server.py secret_guard.py index.html README.md MEMPORT-ROADMAP.md PENDING-FEATURES.md ./
COPY docs ./docs

# Match Membot container UID (10001) so shared cartridge & import volumes have seamless permissions on Linux/macOS/Windows.
RUN useradd --system --uid 10001 --home-dir /opt/memport memport \
 && mkdir -p /data/cartridges /data/drafts /data/memport /data/import \
 && chown -R memport:memport /data /opt/memport

ENV MEMPORT_WORKSPACE_DIR=/data \
    MEMPORT_CARTRIDGES_DIR=/data/cartridges \
    MEMPORT_DRAFTS_DIR=/data/drafts \
    MEMPORT_DB_PATH=/data/memport/memport_bus.db \
    MEMPORT_PORT=8350

USER memport
EXPOSE 8350

HEALTHCHECK --interval=20s --timeout=4s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8350/health', timeout=3)" || exit 1

CMD ["python", "server.py", "--host", "0.0.0.0", "--port", "8350"]
