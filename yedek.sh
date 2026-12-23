#!/usr/bin/env bash
# Spring yedegi: kod + ai-sites (venv/node_modules haric). .env yedege girer, dosyayi paylasma.
set -euo pipefail
cd "$(dirname "$0")"
HEDEF="${1:-$HOME/spring-yedekler}"; mkdir -p "$HEDEF"
DAMGA=$(date +%Y%m%d-%H%M%S)
tar --exclude=.venv --exclude='*/node_modules' --exclude='*/__pycache__' --exclude=.git \
  -czf "$HEDEF/spring-$DAMGA.tar.gz" .
chmod 600 "$HEDEF/spring-$DAMGA.tar.gz"
echo "Yedek: $HEDEF/spring-$DAMGA.tar.gz"
echo "Not: Docker volume'lardaki sohbetler bu yedekte degil; compose proje adi spring-ai-factory kalirsa veriler devam eder."
