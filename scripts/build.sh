#!/usr/bin/env bash
# scripts/build.sh
# Builds the static JupyterLite + xeus-octave WebAssembly demo (dist-pages/)
# and exports the verified standalone WASM bundle (dist-wasm/).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK_DIR="${WORK_DIR:-$ROOT_DIR/build-work}"
OUT_PAGES="${OUT_PAGES:-$ROOT_DIR/dist-pages}"
OUT_WASM="${OUT_WASM:-$ROOT_DIR/dist-wasm}"
OCTAVE_CHANNEL="${OCTAVE_CHANNEL:-https://prefix.dev/emscripten-forge/6x}"
CONDA_CHANNEL="${CONDA_CHANNEL:-https://prefix.dev/conda-forge}"
EXTRA_PACKAGES="${EXTRA_PACKAGES:-}"

WASM_PREFIX="$WORK_DIR/envs/xeus-octave"
HOST_PREFIX="$WORK_DIR/envs/xeus-lite-host"

mkdir -p "$WORK_DIR/envs" "$OUT_PAGES" "$OUT_WASM"

# 1. Locate or bootstrap micromamba
MAMBA_BIN="$(command -v micromamba || true)"
if [[ -z "$MAMBA_BIN" ]]; then
  MAMBA_BIN="$WORK_DIR/bin/micromamba"
  if [[ ! -x "$MAMBA_BIN" ]]; then
    mkdir -p "$WORK_DIR/bin"
    ARCH="$(uname -m)"
    OS="$(uname -s | tr '[:upper:]' '[:lower:]')"
    case "${OS}-${ARCH}" in
      linux-x86_64)   SUB="linux-64" ;;
      linux-aarch64)  SUB="linux-aarch64" ;;
      darwin-arm64)   SUB="osx-arm64" ;;
      darwin-x86_64)  SUB="osx-64" ;;
      *) echo "Unsupported host platform: ${OS}-${ARCH}" >&2; exit 1 ;;
    esac
    echo "==> Downloading micromamba ($SUB)..."
    curl -fsSL "https://micro.mamba.pm/api/micromamba/${SUB}/latest" | tar -xj -C "$WORK_DIR/bin" --strip-components=1 bin/micromamba
    chmod +x "$MAMBA_BIN"
  fi
fi

# 2. Install emscripten-wasm32 GNU Octave + xeus-octave
echo "==> Resolving emscripten-wasm32 xeus-octave from $OCTAVE_CHANNEL"
rm -rf "$WASM_PREFIX"
WASM_SPECS=(xeus-octave)
if [[ -n "$EXTRA_PACKAGES" ]]; then
  # shellcheck disable=SC2206
  WASM_SPECS+=($EXTRA_PACKAGES)
fi

"$MAMBA_BIN" create -y \
  --platform=emscripten-wasm32 \
  --prefix="$WASM_PREFIX" \
  --override-channels \
  -c "$OCTAVE_CHANNEL" \
  -c "$CONDA_CHANNEL" \
  "${WASM_SPECS[@]}"

"$MAMBA_BIN" list --prefix="$WASM_PREFIX" | grep -E "octave|emscripten|openblas|xeus" || true

# 3. Create or reuse host JupyterLite builder environment
if [[ ! -x "$HOST_PREFIX/bin/jupyter" ]]; then
  echo "==> Creating host JupyterLite builder environment..."
  "$MAMBA_BIN" create -y \
    --prefix="$HOST_PREFIX" \
    --override-channels \
    -c "$CONDA_CHANNEL" \
    python=3.12 jupyterlite-core "jupyterlite-xeus>=4.0" jupyter_server jupyterlab notebook python-libarchive-c
fi

# 4. Build static JupyterLite + xeus-octave app (bind-mount safe cleanup)
echo "==> Building static JupyterLite + xeus-octave app -> $OUT_PAGES/app"
mkdir -p "$OUT_PAGES"
find "$OUT_PAGES" -mindepth 1 -maxdepth 1 -exec rm -rf {} +

PATH="$(dirname "$MAMBA_BIN"):$HOST_PREFIX/bin:$PATH" \
  "$HOST_PREFIX/bin/jupyter" lite build \
    --config "$ROOT_DIR/jupyter-lite.json" \
    --XeusAddon.prefix="$WASM_PREFIX" \
    --contents "$ROOT_DIR/content" \
    --output-dir "$OUT_PAGES/app"

# 5. Export standalone SHA-256 verified WASM bundle -> dist-wasm/
echo "==> Packing standalone verified WASM bundle -> $OUT_WASM"
"$HOST_PREFIX/bin/python" "$ROOT_DIR/scripts/pack-assets.py" \
  --wasm-prefix "$WASM_PREFIX" \
  --lite-dir "$OUT_PAGES/app" \
  --out-dir "$OUT_WASM" \
  --channel "$OCTAVE_CHANNEL"

# 6. Stage static landing page & metadata into dist-pages/
cp "$ROOT_DIR/web/index.html" "$OUT_PAGES/index.html"
cp "$ROOT_DIR/web/styles.css" "$OUT_PAGES/styles.css"
cp "$ROOT_DIR/web/app.js" "$OUT_PAGES/app.js"
mkdir -p "$OUT_PAGES/wasm"
cp "$OUT_WASM/runtime-assets.json" "$OUT_PAGES/wasm/runtime-assets.json"
cp "$OUT_WASM/package/octave-lock.json" "$OUT_PAGES/wasm/octave-lock.json"
touch "$OUT_PAGES/.nojekyll"

echo "==> Done."
echo "    Pages site      : $OUT_PAGES"
echo "    Standalone WASM : $OUT_WASM"
