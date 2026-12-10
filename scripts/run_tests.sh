#!/usr/bin/env sh
# Backend tests, frontend tests, lint and production build. Stops at the first failure.
set -e
cd "$(dirname "$0")/.."
(cd backend && python -m pytest -q)
(cd frontend && npm run lint && npm test && npm run build)
