#!/bin/zsh
# Fetch the inpainting model (196 MB) into the user cache, or $ITT_HOME; skipped when already there and intact.
set -e
home="${ITT_HOME:-${XDG_CACHE_HOME:-$HOME/.cache}/image-text-translate}"
model="$home/big-lama.pt"
sha=7ba7aa7ac37a4d41fdbbeba3a2af7ead18058552997e3a3cd1a3b2210c9e6b4c
intact() { [[ -f "$1" && "$(shasum -a 256 "$1" | cut -d' ' -f1)" == "$sha" ]] }
if ! intact "$model"; then
  mkdir -p "$home"
  # a mirror can be given in ITT_MODEL_URL; only a download with the right checksum gets the final name
  curl -fL --retry 3 -o "$model.part" "${ITT_MODEL_URL:-https://github.com/enesmsahin/simple-lama-inpainting/releases/download/v0.1.0/big-lama.pt}"
  intact "$model.part" || { rm -f "$model.part"; echo "checksum mismatch, download discarded" >&2; exit 1; }
  mv "$model.part" "$model"
fi
echo "ready: $model"
