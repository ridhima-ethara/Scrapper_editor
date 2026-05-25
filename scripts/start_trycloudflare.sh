#!/usr/bin/env bash
set -euo pipefail

PORT="${PORT:-8000}"

if ! command -v cloudflared >/dev/null 2>&1; then
  echo "cloudflared is not installed."
  echo "Install it with: brew install cloudflare/cloudflare/cloudflared"
  exit 1
fi

echo "Opening a random public URL for http://127.0.0.1:${PORT}"
exec cloudflared tunnel --url "http://127.0.0.1:${PORT}"
