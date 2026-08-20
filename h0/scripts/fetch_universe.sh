#!/usr/bin/env bash
# Atualiza a lista de simbolos negociaveis. Rodar mensalmente.
set -e
DIR="$(dirname "$0")/../data"
mkdir -p "$DIR"
for ex in nasdaq nyse amex; do
  curl -sf -o "$DIR/${ex}.json" \
    "https://raw.githubusercontent.com/rreichel3/US-Stock-Symbols/main/${ex}/${ex}_full_tickers.json"
  echo "ok ${ex}"
done
