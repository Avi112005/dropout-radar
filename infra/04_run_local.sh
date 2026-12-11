#!/usr/bin/env bash
# Stage 4: run MCP Toolbox + the Dropout Radar web app locally (or in Cloud Shell).
source "$(dirname "$0")/_common.sh"
TOOLBOX_VERSION="${TOOLBOX_VERSION:-1.19.0}"
PORT="${PORT:-8080}"

case "$(uname -s)" in
  Linux*) OS=linux; BIN=toolbox/toolbox ;;
  Darwin*) OS=darwin; BIN=toolbox/toolbox ;;
  MINGW*|MSYS*|CYGWIN*) OS=windows; BIN=toolbox/toolbox.exe ;;
  *) echo "Unsupported OS $(uname -s)" >&2; exit 1 ;;
esac
case "$(uname -m)" in x86_64|amd64) ARCH=amd64 ;; arm64|aarch64) ARCH=arm64 ;; *) echo "Unsupported arch" >&2; exit 1 ;; esac

if [[ ! -x "${BIN}" ]]; then
  echo "==> Downloading MCP Toolbox v${TOOLBOX_VERSION} (${OS}/${ARCH}) from Google's release bucket..."
  curl -fsSL -o "${BIN}" "https://storage.googleapis.com/mcp-toolbox-for-databases/v${TOOLBOX_VERSION}/${OS}/${ARCH}/$(basename "${BIN}")"
  chmod +x "${BIN}"
fi

echo "==> Rendering toolbox/tools.yaml..."
"${PYTHON}" toolbox/render_tools_yaml.py

echo "==> Starting MCP Toolbox on 127.0.0.1:5000..."
"./${BIN}" --config toolbox/tools.yaml --address 127.0.0.1 --port 5000 --disable-version-check &
TOOLBOX_PID=$!
trap 'kill ${TOOLBOX_PID} 2>/dev/null || true' EXIT
for _ in $(seq 1 30); do curl -s -o /dev/null http://127.0.0.1:5000/ && break; sleep 1; done
echo "    MCP Toolbox ready."

echo "==> Dropout Radar on http://localhost:${PORT}  (Cloud Shell: Web Preview -> port ${PORT})"
"${PYTHON}" -m streamlit run app/dashboard.py --server.port="${PORT}" --server.address=0.0.0.0 --server.headless=true
