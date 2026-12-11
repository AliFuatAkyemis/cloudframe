#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
VENV_PYTHON="$BACKEND_DIR/.venv/bin/python"

PYTHON_BIN=""
if [[ -x "$VENV_PYTHON" ]] && "$VENV_PYTHON" -c "import fastapi, uvicorn, multipart, PIL" 2>/dev/null; then
  PYTHON_BIN="$VENV_PYTHON"
elif command -v python3 >/dev/null 2>&1 && python3 -c "import fastapi, uvicorn, multipart, PIL" 2>/dev/null; then
  PYTHON_BIN="$(command -v python3)"
else
  echo "Error: Python backend dependencies (fastapi, uvicorn, python-multipart, Pillow) were not found."
  echo "Run:"
  echo "  python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements.txt"
  exit 1
fi

if [[ ! -d "$FRONTEND_DIR/node_modules" ]]; then
  echo "Error: Frontend dependencies not installed in $FRONTEND_DIR/node_modules"
  echo "Run:"
  echo "  cd frontend && npm install"
  exit 1
fi

BACKEND_PID=""
FRONTEND_PID=""

terminate_tree() {
  local pid="$1"
  if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
    pkill -TERM -P "$pid" 2>/dev/null || true
    kill -TERM "$pid" 2>/dev/null || true
  fi
}

cleanup() {
  trap - SIGINT SIGTERM EXIT
  echo ""
  echo "Shutting down CloudFrame servers..."
  terminate_tree "$FRONTEND_PID"
  terminate_tree "$BACKEND_PID"
  wait "$FRONTEND_PID" 2>/dev/null || true
  wait "$BACKEND_PID" 2>/dev/null || true
  echo "Stopped."
}

trap cleanup SIGINT SIGTERM EXIT

echo "Starting CloudFrame..."
echo "  Python   : $PYTHON_BIN"
echo "  Frontend : http://localhost:5173"
echo "  Backend  : http://localhost:8000"
echo "  Health   : http://localhost:8000/api/health"
echo "Press Ctrl+C to stop both services."
echo ""

(
  cd "$BACKEND_DIR"
  exec "$PYTHON_BIN" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
) &
BACKEND_PID=$!

(
  cd "$FRONTEND_DIR"
  exec npm run dev
) &
FRONTEND_PID=$!

while kill -0 "$BACKEND_PID" 2>/dev/null && kill -0 "$FRONTEND_PID" 2>/dev/null; do
  wait -n "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null || break
done
