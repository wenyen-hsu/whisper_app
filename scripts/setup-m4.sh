#!/bin/bash
# Install whisper_app on an Apple Silicon Mac (M4 mini and other arm64 Macs).
# Audio and the model stay on this machine. Re-running is safe.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ "$(uname -s)" != "Darwin" || "$(uname -m)" != "arm64" ]]; then
  echo "This script only runs on Apple Silicon macOS (arm64)." >&2
  exit 1
fi

if ! xcode-select -p >/dev/null 2>&1; then
  echo "Install Xcode Command Line Tools first, then run this script again:" >&2
  echo "  xcode-select --install" >&2
  exit 1
fi

if ! command -v brew >/dev/null 2>&1; then
  echo "Install Homebrew from https://brew.sh and then run this script again." >&2
  exit 1
fi

echo "Installing cmake, ffmpeg, python@3.10, and node via Homebrew..."
brew install cmake ffmpeg python@3.10 node

PY="$(brew --prefix python@3.10)/bin/python3.10"
if [[ ! -x "$PY" ]]; then
  echo "python3.10 not found at $PY" >&2
  exit 1
fi

if [[ ! -f whisper.cpp/CMakeLists.txt ]]; then
  if [[ -d whisper.cpp ]] && [[ -n "$(find whisper.cpp -mindepth 1 -print -quit)" ]]; then
    echo "whisper.cpp already exists but is not a whisper.cpp checkout." >&2
    echo "Move that directory aside, then run this script again. It was not deleted." >&2
    exit 1
  fi
  git clone --depth 1 https://github.com/ggml-org/whisper.cpp.git whisper.cpp
fi

echo "Building whisper.cpp with Metal..."
cmake -B whisper.cpp/build -S whisper.cpp -DGGML_METAL=ON -DCMAKE_BUILD_TYPE=Release
cmake --build whisper.cpp/build -j"$(sysctl -n hw.ncpu)" --config Release

CLI=""
if [[ -x whisper.cpp/build/bin/whisper-cli ]]; then
  CLI="$ROOT/whisper.cpp/build/bin/whisper-cli"
elif [[ -x whisper.cpp/build/bin/main ]]; then
  CLI="$ROOT/whisper.cpp/build/bin/main"
  ln -sfn "$CLI" "$ROOT/whisper.cpp/build/bin/whisper-cli"
  CLI="$ROOT/whisper.cpp/build/bin/whisper-cli"
else
  echo "whisper-cli was not produced under whisper.cpp/build/bin." >&2
  exit 1
fi

MODEL_DIR="$HOME/.local/share/whispercpp"
MODEL="$MODEL_DIR/ggml-medium.bin"
mkdir -p "$MODEL_DIR"
# Medium is about 1.5 GB. Skip the download when a real file is already there.
if [[ ! -f "$MODEL" || "$(stat -f%z "$MODEL")" -lt 1000000000 ]]; then
  echo "Downloading ggml-medium.bin (about 1.5 GB)..."
  curl -L --fail --retry 3 -o "$MODEL.partial" \
    "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-medium.bin"
  mv "$MODEL.partial" "$MODEL"
fi

if ! "$CLI" --help 2>&1 | grep -q -- "--output-srt"; then
  echo "whisper-cli at $CLI does not support --output-srt." >&2
  exit 1
fi

echo "Creating Python 3.10 virtualenv..."
"$PY" -m venv "$ROOT/.venv"
"$ROOT/.venv/bin/python" -m pip install -U pip
"$ROOT/.venv/bin/pip" install -r "$ROOT/requirements.txt"

if [[ -f frontend/package-lock.json ]]; then
  echo "Installing frontend packages..."
  (cd frontend && npm ci)
fi

echo
echo "M4 setup finished."
echo "  machine: $(sysctl -n hw.model 2>/dev/null || true) $(uname -m)"
echo "  cli:     $CLI"
echo "  model:   $MODEL ($(stat -f%z "$MODEL") bytes)"
echo "Start the app with: ./scripts/run-m4.sh"
