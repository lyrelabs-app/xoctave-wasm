#!/usr/bin/env bash
# scripts/build-from-source.sh
# Compiles feature-complete GNU Octave + xeus-octave for emscripten-wasm32
# from emscripten-forge/recipes using rattler-build, enabling FFTW3, HDF5,
# GLPK, Qhull, Qrupdate, SUNDIALS, SuiteSparse, ARPACK, PCRE2, and .oct support.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK_DIR="${WORK_DIR:-$ROOT_DIR/build-work}"
MAMBA_BIN="${MAMBA_BIN:?MAMBA_BIN must be set}"
OCTAVE_CHANNEL="${OCTAVE_CHANNEL:-https://prefix.dev/emscripten-forge/6x}"
CONDA_CHANNEL="${CONDA_CHANNEL:-https://prefix.dev/conda-forge}"
RECIPES_REPO="${RECIPES_REPO:-https://github.com/emscripten-forge/recipes.git}"
RECIPES_BRANCH="${RECIPES_BRANCH:-emscripten-6x}"
RESOLVED_JSON="${RESOLVED_JSON:?RESOLVED_JSON must be set}"

TOOLS_PREFIX="$WORK_DIR/envs/rattler-tools"
RECIPES_DIR="$WORK_DIR/emscripten-forge-recipes"
LOCAL_CHANNEL="$WORK_DIR/local-wasm-channel"

mkdir -p "$LOCAL_CHANNEL"

# 1. Install rattler-build + python in host tools prefix
if [[ ! -x "$TOOLS_PREFIX/bin/rattler-build" ]]; then
  echo "==> Installing rattler-build into $TOOLS_PREFIX ..."
  "$MAMBA_BIN" create -y \
    --prefix="$TOOLS_PREFIX" \
    --override-channels \
    -c "$CONDA_CHANNEL" \
    python=3.12 rattler-build git
fi

# 2. Clone emscripten-forge/recipes (emscripten-6x branch, falling back to main)
if [[ ! -d "$RECIPES_DIR/.git" ]]; then
  echo "==> Cloning $RECIPES_REPO ($RECIPES_BRANCH) ..."
  if ! git clone --depth 1 --branch "$RECIPES_BRANCH" "$RECIPES_REPO" "$RECIPES_DIR"; then
    git clone --depth 1 "$RECIPES_REPO" "$RECIPES_DIR"
  fi
fi

OCTAVE_RECIPE_YAML="$(find "$RECIPES_DIR" -path "*/octave/recipe.yaml" | head -n 1)"
XEUS_OCTAVE_RECIPE_YAML="$(find "$RECIPES_DIR" -path "*/xeus-octave/recipe.yaml" | head -n 1)"
VARIANT_YAML="$(find "$RECIPES_DIR" -maxdepth 2 -name "variant.yaml" | head -n 1)"

if [[ -z "$OCTAVE_RECIPE_YAML" || -z "$XEUS_OCTAVE_RECIPE_YAML" || -z "$VARIANT_YAML" ]]; then
  echo "ERROR: Could not locate octave / xeus-octave / variant.yaml in $RECIPES_DIR" >&2
  exit 1
fi

OCTAVE_RECIPE_DIR="$(dirname "$OCTAVE_RECIPE_YAML")"
XEUS_OCTAVE_RECIPE_DIR="$(dirname "$XEUS_OCTAVE_RECIPE_YAML")"

# 3. Patch octave recipe to enable all C++ & Fortran libraries available on channel
CPP_LIBS="$("$TOOLS_PREFIX/bin/python" - "$RESOLVED_JSON" <<'PYCODE'
import json
import sys
libs = json.load(open(sys.argv[1]))['cppLibs']
if not ({'suitesparse-static', 'suitesparse', 'libumfpack-static'} & set(libs)):
    sys.exit('SuiteSparse/UMFPACK is required for the source build but unavailable on the selected channel')
print(' '.join(libs))
PYCODE
)"
OCTAVE_BUILD_CHANNELS=(-c "$OCTAVE_CHANNEL" -c "$CONDA_CHANNEL")
if [[ " $CPP_LIBS " != *" fftw "* && " $CPP_LIBS " != *" fftw-static "* ]]; then
  echo "==> Building double and single precision FFTW for WebAssembly ..."
  "$TOOLS_PREFIX/bin/rattler-build" build \
    --recipe "$ROOT_DIR/recipes/fftw-static/recipe.yaml" \
    --variant-config "$VARIANT_YAML" \
    --target-platform emscripten-wasm32 \
    -c "$OCTAVE_CHANNEL" -c "$CONDA_CHANNEL" \
    --output-dir "$LOCAL_CHANNEL"
  CPP_LIBS="$CPP_LIBS fftw-static"
  OCTAVE_BUILD_CHANNELS=(-c "file://$LOCAL_CHANNEL" "${OCTAVE_BUILD_CHANNELS[@]}")
fi
# shellcheck disable=SC2086
"$TOOLS_PREFIX/bin/python" "$ROOT_DIR/scripts/patch-octave-recipe.py" \
  --recipe-dir "$OCTAVE_RECIPE_DIR" \
  --libs $CPP_LIBS

# 4. Compile GNU Octave for emscripten-wasm32
echo "==> Compiling feature-complete GNU Octave (emscripten-wasm32) via rattler-build ..."
"$TOOLS_PREFIX/bin/rattler-build" build \
  --recipe "$OCTAVE_RECIPE_YAML" \
  --variant-config "$VARIANT_YAML" \
  --target-platform emscripten-wasm32 \
  "${OCTAVE_BUILD_CHANNELS[@]}" \
  --output-dir "$LOCAL_CHANNEL"

# 5. Recompile xeus-octave against the newly built feature-complete liboctave
echo "==> Compiling xeus-octave against feature-complete liboctave ..."
"$TOOLS_PREFIX/bin/rattler-build" build \
  --recipe "$XEUS_OCTAVE_RECIPE_YAML" \
  --variant-config "$VARIANT_YAML" \
  --target-platform emscripten-wasm32 \
  -c "file://$LOCAL_CHANNEL" \
  -c "$OCTAVE_CHANNEL" \
  -c "$CONDA_CHANNEL" \
  --output-dir "$LOCAL_CHANNEL"

echo "==> Local feature-complete WASM packages ready in $LOCAL_CHANNEL"
