#!/bin/bash
# Start the local API on port 8001, which the React dev server proxies to.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ ! -x "$ROOT/.venv/bin/uvicorn" ]]; then
  echo "Run ./scripts/setup-m4.sh first." >&2
  exit 1
fi

MODEL="${WHISPER_MODEL_PATH:-$HOME/.local/share/whispercpp/ggml-medium.bin}"
if [[ ! -f "$MODEL" ]]; then
  echo "Model not found: $MODEL" >&2
  echo "Run ./scripts/setup-m4.sh first." >&2
  exit 1
fi

export WHISPER_MODEL_PATH="$MODEL"
if [[ -x "$ROOT/whisper.cpp/build/bin/whisper-cli" ]]; then
  export WHISPER_CLI="$ROOT/whisper.cpp/build/bin/whisper-cli"
fi

echo "API:      http://127.0.0.1:8001"
echo "Frontend: cd frontend && npm start   then open http://127.0.0.1:3000"
exec "$ROOT/.venv/bin/uvicorn" src.api.main:app --host 127.0.0.1 --port 8001
