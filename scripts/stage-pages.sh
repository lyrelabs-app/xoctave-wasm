#!/usr/bin/env bash
# scripts/stage-pages.sh
# Stages example/github-pages-example/, src/ SDK, and WASM manifest metadata into dist-pages/.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_WASM="${1:?OUT_WASM required}"
OUT_PAGES="${2:?OUT_PAGES required}"

mkdir -p "$OUT_PAGES" "$OUT_PAGES/wasm" "$OUT_PAGES/sdk"
cp "$ROOT_DIR/example/github-pages-example/index.html" "$OUT_PAGES/index.html"
cp "$ROOT_DIR/example/github-pages-example/styles.css" "$OUT_PAGES/styles.css"
cp "$ROOT_DIR/example/github-pages-example/app.js" "$OUT_PAGES/app.js"
cp -R "$ROOT_DIR/src/." "$OUT_PAGES/sdk/"

cp "$OUT_WASM/runtime-assets.json" "$OUT_PAGES/wasm/runtime-assets.json"
cp "$OUT_WASM/package/octave-lock.json" "$OUT_PAGES/wasm/octave-lock.json"
if [[ -f "$OUT_WASM/package/catalog.json" ]]; then
  cp "$OUT_WASM/package/catalog.json" "$OUT_PAGES/wasm/catalog.json"
fi
touch "$OUT_PAGES/.nojekyll"
