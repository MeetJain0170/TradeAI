#!/bin/sh
set -eu

ollama serve &
pid=$!

until ollama list >/dev/null 2>&1; do
  sleep 2
done

ollama pull "${OLLAMA_MODEL:-qwen3:8b}"

wait "$pid"
