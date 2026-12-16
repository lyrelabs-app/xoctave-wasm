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
    req = urllib.request.Request(url, headers={"User-Agent": "xoctave-wasm-builder/0.1.0"})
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel", default="https://prefix.dev/emscripten-forge/6x")
    parser.add_argument("--platform", default="emscripten-wasm32")
    parser.add_argument("--no-forge", action="store_true")
    parser.add_argument("--extra", default="")
    parser.add_argument("--out-json", type=Path, default=None)
    args = parser.parse_args()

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
