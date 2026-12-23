#!/usr/bin/env sh
# One-command install + start (Linux/macOS): setup, build, run.
set -eu
cd "$(dirname "$0")"
if ! command -v docker >/dev/null 2>&1; then
  echo 'Docker is not installed. Install Docker Desktop/Engine first: https://docs.docker.com/get-docker/' >&2
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  echo 'Docker Compose plugin is missing. Install Docker Desktop or the compose plugin.' >&2
  exit 1
fi
./setup.sh
docker compose up --build -d
printf '\nSpring is starting at http://localhost:3000 (give it a few seconds).\nStop with: docker compose down\n'
