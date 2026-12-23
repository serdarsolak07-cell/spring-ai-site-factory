#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
.venv/bin/python -m pytest -q tests/
(cd tool-router && npm install --no-audit --no-fund && npm test)
node tokens/build.mjs
printf 'Offline tests passed. For full integration run: docker compose up --build -d\n'
