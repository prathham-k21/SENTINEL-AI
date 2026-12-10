#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ ! -f "$ROOT_DIR/.env" ]; then
  cp "$ROOT_DIR/.env.example" "$ROOT_DIR/.env"
  echo "Created $ROOT_DIR/.env from .env.example"
else
  echo "$ROOT_DIR/.env already exists; skipping."
fi

if [ ! -f "$ROOT_DIR/backend/.env" ]; then
  cp "$ROOT_DIR/backend/.env.example" "$ROOT_DIR/backend/.env"
  echo "Created $ROOT_DIR/backend/.env from backend/.env.example"
else
  echo "$ROOT_DIR/backend/.env already exists; skipping."
fi

echo "Setup complete. Review .env files before running 'docker compose up -d --build'."
