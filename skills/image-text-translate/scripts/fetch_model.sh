#!/bin/zsh
# Fetch the inpainting model (196 MB) into the user cache, or $ITT_HOME; skipped when already there and intact.
set -e
home="${ITT_HOME:-${XDG_CACHE_HOME:-$HOME/.cache}/image-text-translate}"
mkdir -p "$home"
model="$home/big-lama.pt"
sha=7ba7aa7ac37a4d41fdbbeba3a2af7ead18058552997e3a3cd1a3b2210c9e6b4c
intact() { [[ -f "$model" && "$(shasum -a 256 "$model" | cut -d' ' -f1)" == "$sha" ]] }
if ! intact; then
  # a mirror can be given in ITT_MODEL_URL; the checksum is verified either way
  curl -fL --retry 3 -o "$model" "${ITT_MODEL_URL:-https://github.com/enesmsahin/simple-lama-inpainting/releases/download/v0.1.0/big-lama.pt}"
  intact || { echo "checksum mismatch, delete and retry: $model" >&2; exit 1; }
fi
echo "ready: $model"
