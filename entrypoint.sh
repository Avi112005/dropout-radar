#!/usr/bin/env bash
# Cloud Run entrypoint: render tools.yaml, start MCP Toolbox on loopback, then the app.
set -euo pipefail
python toolbox/render_tools_yaml.py --output /tmp/tools.yaml
toolbox --config /tmp/tools.yaml --address 127.0.0.1 --port 5000 --disable-reload --disable-version-check &
for _ in $(seq 1 30); do (echo > /dev/tcp/127.0.0.1/5000) 2>/dev/null && break; sleep 1; done
exec python -m streamlit run app/dashboard.py --server.port="${PORT:-8080}" --server.address=0.0.0.0 \
  --server.headless=true --server.enableCORS=false --server.enableXsrfProtection=false
