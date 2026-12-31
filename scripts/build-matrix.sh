#!/usr/bin/env bash
# scripts/build-matrix.sh
# Builds multiple GNU Octave WASM profiles side-by-side while keeping the default xoctave
# profile mounted at dist-pages/app/ and dist-wasm/package/ for 100% backward compatibility.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK_DIR="${WORK_DIR:-$ROOT_DIR/build-work}"
OUT_PAGES="${OUT_PAGES:-$ROOT_DIR/dist-pages}"
OUT_WASM="${OUT_WASM:-$ROOT_DIR/dist-wasm}"
BUILD_PROFILES="${BUILD_PROFILES:-xoctave:current:full}"

MATRIX_JSON="$WORK_DIR/octave-matrix.json"
mkdir -p "$WORK_DIR" "$OUT_PAGES" "$OUT_WASM"

python3 "$ROOT_DIR/scripts/resolve-packages.py" \
  --profiles "$BUILD_PROFILES" \
  --channel "${OCTAVE_CHANNEL:-}" \
  --out-json "$MATRIX_JSON"

# 1. Build the default xoctave profile first into dist-pages/app and dist-wasm/
read -r default_engine default_ver default_mode default_channel < <(python3 - "$MATRIX_JSON" <<'PYEND'
import json, sys
p = next(p for p in json.load(open(sys.argv[1]))["profiles"] if p["isDefault"])
print(p["engine"], p["octaveVersion"], p["buildMode"], p["channel"])
PYEND
)
[[ "$default_engine" == xoctave ]] || { echo "The default profile must be a xeus kernel" >&2; exit 1; }
source_default=0
[[ "$default_mode" == "full" ]] && source_default=1
OCTAVE_VERSION="$default_ver" OCTAVE_CHANNEL="$default_channel" \
  BUILD_FROM_SOURCE="${BUILD_FROM_SOURCE:-$source_default}" bash "$ROOT_DIR/scripts/build.sh"

# 2. Build any additional non-default profiles into dist-pages/profiles/<id>/
EXTRA_META="$WORK_DIR/extra-profiles.json"
echo "[]" > "$EXTRA_META"

while IFS=$'\t' read -r pid engine ver mode channel is_def; do
  [[ "$is_def" == "True" ]] && continue
  echo "==> Building secondary Octave profile: $pid ($engine $ver $mode)"
  p_pages="$OUT_PAGES/profiles/$pid"
  p_wasm="$OUT_WASM/profiles/$pid"
  mkdir -p "$p_pages" "$p_wasm"

  if [[ "$engine" == "octave-wasm" ]]; then
    bash "$ROOT_DIR/recipes/legacy-octave7/stage.sh" "$p_pages"
    python3 - "$EXTRA_META" "$p_pages/profile-meta.json" "$pid" <<'PY'
import json, sys
arr = json.loads(open(sys.argv[1]).read())
meta = json.loads(open(sys.argv[2]).read())
meta["appBasePath"] = f"./profiles/{sys.argv[3]}"
arr.append(meta)
open(sys.argv[1], "w").write(json.dumps(arr, indent=2) + "\n")
PY
  else
    bfs="0"
    [[ "$mode" == "full" ]] && bfs="1"
    WORK_DIR="$WORK_DIR/prof-$pid" OUT_PAGES="$p_pages" OUT_WASM="$p_wasm" \
    OCTAVE_VERSION="$ver" OCTAVE_CHANNEL="$channel" BUILD_FROM_SOURCE="$bfs" \
      bash "$ROOT_DIR/scripts/build.sh"
    python3 - "$EXTRA_META" "$p_wasm/package/octave-lock.json" "$pid" "$engine" "$ver" "$mode" "$channel" <<'PY'
import json, sys
arr = json.loads(open(sys.argv[1]).read())
lock = json.loads(open(sys.argv[2]).read())
pid, engine, ver, mode, channel = sys.argv[3:8]
arr.append({
    "id": pid,
    "spec": f"{engine}:{ver}:{mode}",
    "engine": engine,
    "label": f"GNU Octave {lock['info']['octave']} ({mode})",
    "octaveVersion": lock["info"]["octave"],
    "xeusOctaveVersion": lock["info"]["xeusOctave"],
    "buildMode": mode,
    "channel": channel,
    "appBasePath": f"./profiles/{pid}/app",
    "bundlePath": f"profiles/{pid}",
    "isDefault": False,
    "supportsJupyterLite": True,
})
open(sys.argv[1], "w").write(json.dumps(arr, indent=2) + "\n")
PY
  fi
done < <(python3 - "$MATRIX_JSON" <<'PY'
import json, sys
for p in json.load(open(sys.argv[1]))["profiles"]:
    print("\t".join([p["id"], p["engine"], p["octaveVersion"], p["buildMode"], p["channel"], str(p["isDefault"])]))
PY
)

python3 - "$OUT_WASM" "$OUT_PAGES" "$EXTRA_META" <<'PY'
import importlib.util, json, shutil, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("pack_assets", Path("scripts/pack-assets.py"))
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
extras = json.loads(Path(sys.argv[3]).read_text())
if extras:
    mod.register_extra_profiles(Path(sys.argv[1]), extras)
    shutil.copy2(Path(sys.argv[1]) / "package/catalog.json", Path(sys.argv[2]) / "wasm/catalog.json")
    shutil.copy2(Path(sys.argv[1]) / "runtime-assets.json", Path(sys.argv[2]) / "wasm/runtime-assets.json")
PY
