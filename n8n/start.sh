#!/bin/sh
set -eu
FLAG=/home/node/.n8n/.spring-v25-installed
if [ ! -f "$FLAG" ]; then
  echo '[Spring] Importing workflow on first boot...'
  n8n import:workflow --input=/workflows/spring-message.json
  n8n publish:workflow --id=spring-v25-workflow
  touch "$FLAG"
fi
exec n8n start
