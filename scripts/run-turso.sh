#!/usr/bin/env bash
# Starts the server on the Turso database from .env (REALITYSIM_TURSO_URL / REALITYSIM_TURSO_TOKEN), using the Python 3.13 environment.
# One-time setup:  uv venv .venv-turso --python 3.13 && uv pip install --python .venv-turso/bin/python -r requirements.txt -r requirements-turso.txt
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || { echo "Missing .env with REALITYSIM_TURSO_URL and REALITYSIM_TURSO_TOKEN" >&2; exit 1; }
set -a; source .env; set +a
exec .venv-turso/bin/uvicorn backend.main:app --host 127.0.0.1 --port "${PORT:-8000}"
