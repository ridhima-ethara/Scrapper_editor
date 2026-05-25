#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND_DIR="$ROOT_DIR/frontend"
BACKEND_DIR="$ROOT_DIR/backend"
VENV_DIR="$ROOT_DIR/.venv"

if [[ ! -d "$VENV_DIR" ]]; then
  echo ".venv not found. Create it first and install backend dependencies."
  exit 1
fi

if [[ ! -d "$FRONTEND_DIR/node_modules" ]]; then
  echo "frontend/node_modules not found. Installing frontend dependencies..."
  (
    cd "$FRONTEND_DIR"
    npm install --legacy-peer-deps
  )
fi

if [[ -z "${JWT_SECRET:-}" ]]; then
  JWT_SECRET="$(python3 - <<'PY'
import secrets
print(secrets.token_urlsafe(48))
PY
)"
  export JWT_SECRET
  echo "Generated a temporary JWT_SECRET for this session."
fi

export DATABASE_URL="${DATABASE_URL:-postgresql://${USER}@localhost:5432/scrapper_editor}"
export FRONTEND_BUILD_DIR="${FRONTEND_BUILD_DIR:-$FRONTEND_DIR/build}"
export COOKIE_SECURE="${COOKIE_SECURE:-true}"
export COOKIE_SAMESITE="${COOKIE_SAMESITE:-lax}"
export ENABLE_DISCOVERY_CRON="${ENABLE_DISCOVERY_CRON:-false}"
export PORT="${PORT:-8000}"

echo "Building frontend..."
(
  cd "$FRONTEND_DIR"
  npm run build
)

echo "Starting FastAPI on http://127.0.0.1:${PORT}"
cd "$BACKEND_DIR"
source "$VENV_DIR/bin/activate"
exec uvicorn server:app --host 0.0.0.0 --port "$PORT"
