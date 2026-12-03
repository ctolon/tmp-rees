#!/usr/bin/env bash
# Kullanım: up.sh [hook|nohook]
set -euo pipefail
MODE="${1:-hook}"
SRC="$(cd "$(dirname "$0")" && pwd)"
IMG="${LITELLM_IMAGE:-ghcr.io/berriai/litellm:main-stable}"  # kendi sürümünü denemek için LITELLM_IMAGE ver
mkdir -p ~/llt
for f in config.yaml session_hook.py fake_upstream.py; do tr -d '\r' < "$SRC/$f" > ~/llt/$f; done
grep -v 'callbacks:' ~/llt/config.yaml > ~/llt/config_nohook.yaml
CFG=config.yaml; [ "$MODE" = nohook ] && CFG=config_nohook.yaml
podman pod rm -f llt >/dev/null 2>&1 || true
podman pod create --name llt -p 127.0.0.1:4000:4000 -p 127.0.0.1:9000:9000 >/dev/null
podman run -d --pod llt --name llt-pg \
  -e POSTGRES_PASSWORD=pw -e POSTGRES_DB=litellm \
  docker.io/library/postgres:16 >/dev/null
podman run -d --pod llt --name llt-fake --entrypoint python -e PYTHONUNBUFFERED=1 \
  -v ~/llt:/app/cfg:Z $IMG /app/cfg/fake_upstream.py >/dev/null
podman run -d --pod llt --name llt-proxy \
  -v ~/llt:/app/cfg:Z \
  -e DATABASE_URL=postgresql://postgres:pw@127.0.0.1:5432/litellm \
  -e LITELLM_MASTER_KEY=sk-test-1234 \
  -e LITELLM_LOG=DEBUG \
  -e LANGFUSE_PUBLIC_KEY=pk-lf-test -e LANGFUSE_SECRET_KEY=sk-lf-test -e LANGFUSE_HOST=http://127.0.0.1:9000 \
  $IMG --config /app/cfg/$CFG --port 4000 >/dev/null
echo "started mode=$MODE cfg=$CFG"
for i in $(seq 1 90); do
  if curl -sf http://127.0.0.1:4000/health/readiness >/dev/null 2>&1; then
    echo "ready after ${i}x2s"
    exit 0
  fi
  sleep 2
done
echo NOT READY
podman logs --tail 60 llt-proxy
exit 1
