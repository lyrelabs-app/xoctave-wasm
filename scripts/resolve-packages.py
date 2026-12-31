#!/usr/bin/env python3
"""Query emscripten-forge repodata.json to discover available C++ libraries and octave-* Forge packages."""
from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path

FULL_CPP_LIBS = [
    "fftw",
    "hdf5",
    "glpk",
    "qhull",
    "qrupdate",
    "sundials",
    "arpack",
    "openblas",
    "zlib",
    "bzip2",
]


# Emscripten-forge 6x publishes SuiteSparse as static component packages.
SUITESPARSE_COMPONENTS = (
    "libsuitesparseconfig-static", "libamd-static", "libcamd-static",
    "libcolamd-static", "libccolamd-static", "libcholmod-static",
    "libcxsparse-static", "libumfpack-static", "libspqr-static",
    "libklu-static",
)


def fetch_available_names(channel_url: str, platform: str = "emscripten-wasm32") -> set[str]:
    base = channel_url.rstrip("/")
    url = f"{base}/{platform}/repodata.json"
    req = urllib.request.Request(url, headers={"User-Agent": "xoctave-wasm-builder/0.2.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    names: set[str] = set()
    for section in ("packages", "packages.conda"):
        entries = data.get(section)
        if isinstance(entries, dict):
            for info in entries.values():
                if isinstance(info, dict) and isinstance(info.get("name"), str):
                    names.add(info["name"])
    return names


def resolve_spec_lists(
    available: set[str],
    include_forge: bool = True,
    extra_packages: list[str] | None = None,
) -> dict[str, list[str]]:
    cpp_libs = [pkg for pkg in FULL_CPP_LIBS if pkg in available]
    if "fftw" not in available and "fftw-static" in available:
        cpp_libs.append("fftw-static")
    if "suitesparse-static" in available:
        cpp_libs.append("suitesparse-static")
    elif set(SUITESPARSE_COMPONENTS) <= available:
        cpp_libs.extend(SUITESPARSE_COMPONENTS)
    elif "suitesparse" in available:
        cpp_libs.append("suitesparse")
    if "arpack-static" in available:
        cpp_libs = [pkg for pkg in cpp_libs if pkg != "arpack"]
        cpp_libs.append("arpack-static")
    forge_pkgs = (
        sorted(name for name in available if name.startswith("octave-"))
        if include_forge
        else []
    )
    extras = [p.strip() for p in (extra_packages or []) if p.strip()]
    install_specs = ["xeus-octave", *(p for p in cpp_libs if not p.endswith("-static")), *forge_pkgs, *extras]
    # Deduplicate preserving order
    deduped = list(dict.fromkeys(install_specs))
    return {
        "cppLibs": cpp_libs,
        "forgePackages": forge_pkgs,
        "installSpecs": deduped,
    }




# =============================================================================
# Multi-version & multi-engine Octave WASM matrix (backward-compatible extension)
# Default profile ('xoctave') preserves the exact current feature-complete build.
# =============================================================================
DEFAULT_OCTAVE_PROFILES = "xoctave:current:full"

OCTAVE_ENGINES = {
    "xoctave": {
        "label": "GNU Octave (xeus-octave / emscripten-forge)",
        "defaultChannel": "https://prefix.dev/emscripten-forge/6x",
        "supportedVersions": ["current", "11.3", "10.3", "9.4"],
        "allowedBuilds": ["full", "channel"],
        "supportsJupyterLite": True,
        "supportsForgePackages": True,
        "supportsNodeCli": True,
    },
    "octave-wasm": {
        "label": "Legacy Standalone Octave 7.2.0 (rwl/octave-wasm Emscripten)",
        "defaultChannel": "https://github.com/rwl/octave-wasm",
        "supportedVersions": ["7.2.0"],
        "allowedBuilds": ["minimal"],
        "supportsJupyterLite": False,
        "supportsForgePackages": False,
        "supportsNodeCli": False,
    },
}

VERSION_CHANNEL_MAP = {
    "current": "https://prefix.dev/emscripten-forge/6x",
    "11.3": "https://prefix.dev/emscripten-forge/6x",
    "10.3": "https://prefix.dev/emscripten-forge/6x",
    "9.4": "https://prefix.dev/emscripten-forge-dev",
    "7.2.0": "https://github.com/rwl/octave-wasm",
}


def parse_profile_spec(spec: str, channel_override: str = "") -> dict:
    parts = [p.strip() for p in spec.split(":") if p.strip()]
    if len(parts) < 2 or len(parts) > 3:
        raise ValueError(
            f"Invalid Octave profile spec {spec!r}; expected engine:version[:build_mode]"
        )
    engine = parts[0]
    version = parts[1]
    build_mode = parts[2] if len(parts) == 3 else ("full" if engine == "xoctave" else "minimal")

    if engine not in OCTAVE_ENGINES:
        raise ValueError(f"Unsupported Octave engine {engine!r}; choose from {sorted(OCTAVE_ENGINES)}")
    emeta = OCTAVE_ENGINES[engine]
    if version not in emeta["supportedVersions"]:
        raise ValueError(
            f"Unsupported version {version!r} for {engine}; choose from {emeta['supportedVersions']}"
        )
    if build_mode not in emeta["allowedBuilds"]:
        raise ValueError(
            f"Unsupported build mode {build_mode!r} for {engine}; choose from {emeta['allowedBuilds']}"
        )

    channel = channel_override.strip() or VERSION_CHANNEL_MAP.get(version, emeta["defaultChannel"])
    profile_id = f"{engine}-{version}-{build_mode}".replace(".", "_")
    return {
        "id": profile_id,
        "spec": f"{engine}:{version}:{build_mode}",
        "engine": engine,
        "label": emeta["label"],
        "octaveVersion": version,
        "buildMode": build_mode,
        "buildFromSource": build_mode == "full",
        "channel": channel,
        "supportsJupyterLite": emeta["supportsJupyterLite"],
        "supportsForgePackages": emeta["supportsForgePackages"],
        "supportsNodeCli": emeta["supportsNodeCli"],
        "isDefault": engine == "xoctave" and version in {"current", "11.3"} and build_mode == "full",
    }


def resolve_matrix(profile_specs: list[str], channel_override: str = "") -> dict:
    profiles = []
    seen = set()
    for raw in profile_specs:
        s = raw.strip()
        if not s:
            continue
        prof = parse_profile_spec(s, channel_override=channel_override)
        if prof["id"] not in seen:
            seen.add(prof["id"])
            profiles.append(prof)
    if not profiles:
        raise ValueError("At least one Octave profile spec is required")
    if not any(p["isDefault"] for p in profiles):
        profiles[0]["isDefault"] = True
    default_id = next(p["id"] for p in profiles if p["isDefault"])
    return {
        "schemaVersion": 1,
        "defaultProfileId": default_id,
        "profiles": profiles,
    }


def to_github_matrix(matrix: dict) -> dict:
    return {
        "include": [
            {
                "id": p["id"],
                "spec": p["spec"],
                "engine": p["engine"],
                "octaveVersion": p["octaveVersion"],
                "buildMode": p["buildMode"],
                "buildFromSource": "1" if p["buildFromSource"] else "0",
                "channel": p["channel"],
                "isDefault": p["isDefault"],
            }
            for p in matrix["profiles"]
        ]
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel", default="https://prefix.dev/emscripten-forge/6x")
    parser.add_argument("--platform", default="emscripten-wasm32")
    parser.add_argument("--no-forge", action="store_true")
    parser.add_argument("--extra", default="")
    parser.add_argument("--out-json", type=Path, default=None)
    parser.add_argument("--profiles", default=None)
    parser.add_argument("--github-matrix", type=Path, default=None)
    args = parser.parse_args()

    if args.profiles is not None:
        matrix = resolve_matrix(
            [s.strip() for s in args.profiles.split(",") if s.strip()],
            channel_override="" if args.channel == "https://prefix.dev/emscripten-forge/6x" else args.channel,
        )
        if args.out_json:
            args.out_json.parent.mkdir(parents=True, exist_ok=True)
            args.out_json.write_text(json.dumps(matrix, indent=2) + "\n", encoding="utf-8")
        if args.github_matrix:
            args.github_matrix.parent.mkdir(parents=True, exist_ok=True)
            args.github_matrix.write_text(json.dumps(to_github_matrix(matrix)) + "\n", encoding="utf-8")
        print(f"Resolved {len(matrix['profiles'])} Octave WASM profile(s): {[p['spec'] for p in matrix['profiles']]}")
        return

    available = fetch_available_names(args.channel, args.platform)
    resolved = resolve_spec_lists(
        available,
        include_forge=not args.no_forge,
        extra_packages=args.extra.split(),
    )
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(resolved, indent=2) + "\n", encoding="utf-8")
    print(" ".join(resolved["installSpecs"]))


if __name__ == "__main__":
    main()
