#!/usr/bin/env sh
# Automatic first-time setup: creates .env with random internal keys.
set -eu
cd "$(dirname "$0")"
if [ -f .env ]; then
  echo '.env exists; leaving secrets unchanged.'
else
  if ! command -v openssl >/dev/null 2>&1; then echo 'openssl is required'; exit 1; fi
  umask 077
  cat > .env <<CONFIG
SPRING_KEY=$(openssl rand -hex 32)
ROUTER_KEY=$(openssl rand -hex 32)
TOOLS_TOKEN=$(openssl rand -hex 32)
INTERNAL_KEY=$(openssl rand -hex 32)
N8N_ENCRYPTION_KEY=$(openssl rand -hex 32)
DEEPSEEK_API_KEY=
DEEPSEEK_MODEL=deepseek-chat
NVIDIA_API_KEY=
NVIDIA_API_KEY_2=
NVIDIA_MODEL=nvidia/nemotron-3-ultra-550b-a55b
NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1
LOCAL_MODEL=unsloth-local
LOCAL_MODEL_URL=http://host.docker.internal:8000/v1/chat/completions
AI_SITES_PATH=./ai-sites
SCRAPE_ALLOWED_HOSTS=
CONTEXT_TOKENS=8192
CONTEXT_ESIK=0.8
ORTAK_HAFIZA_URL=
ORTAK_HAFIZA_SIFRE=
CONFIG
  chmod 600 .env
  echo 'Generated .env with random secrets.'
fi
printf '\nStart: ./start.sh\nUI: http://localhost:3000\nn8n: http://localhost:5678\n'
