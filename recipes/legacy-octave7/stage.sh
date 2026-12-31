#!/usr/bin/env bash
# recipes/legacy-octave7/stage.sh
# Stages metadata and optional build output for the legacy rwl/octave-wasm (GNU Octave 7.2.0) profile.
set -euo pipefail

OUT_DIR="${1:?OUT_DIR required}"
mkdir -p "$OUT_DIR"

cat > "$OUT_DIR/profile-meta.json" <<EOF
{
  "id": "octave-wasm-7_2_0-minimal",
  "spec": "octave-wasm:7.2.0:minimal",
  "engine": "octave-wasm",
  "label": "Legacy Standalone Octave 7.2.0 (rwl/octave-wasm)",
  "octaveVersion": "7.2.0",
  "buildMode": "minimal",
  "channel": "https://github.com/rwl/octave-wasm",
  "supportsJupyterLite": false,
  "isDefault": false,
  "notes": "Headless GNU Octave 7.2.0 Emscripten Web Worker runtime (feval binding)."
}
EOF
