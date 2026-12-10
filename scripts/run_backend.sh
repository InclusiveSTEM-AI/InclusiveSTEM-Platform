#!/usr/bin/env sh
# Start the API (development). Run from anywhere.
cd "$(dirname "$0")/../backend" || exit 1
exec uvicorn main:app --reload --port "${PORT:-8000}"
