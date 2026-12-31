#!/usr/bin/env python3
"""Export empack-packed xeus-octave WASM files + octave-lock.json + SHA-256 runtime-assets.json."""
from __future__ import annotations

import argparse
import hashlib
import os
import json
import shutil
from pathlib import Path


def sha256_file(path: Path) -> tuple[int, str]:
    h = hashlib.sha256()
    total = 0
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
            total += len(chunk)
    return total, h.hexdigest()


PACKAGE_VERSION = "0.2.0"
DEFAULT_BUNDLE_REV = 2


def collect_conda_lock(wasm_prefix: Path, channel: str, bundle_rev: int = DEFAULT_BUNDLE_REV) -> dict:
    packages = {}
    meta_dir = wasm_prefix / "conda-meta"
    if meta_dir.is_dir():
        for mf in sorted(meta_dir.glob("*.json")):
            try:
                data = json.loads(mf.read_text(encoding="utf-8"))
            except Exception:
                continue
            name = data.get("name", mf.stem)
            packages[name] = {
                "version": data.get("version"),
                "build": data.get("build"),
                "fn": data.get("fn"),
                "sha256": data.get("sha256"),
                "url": data.get("url"),
                "license": data.get("license"),
            }
    octave_ver = (packages.get("octave") or {}).get("version") or "unknown"
    xeus_ver = (packages.get("xeus-octave") or {}).get("version") or "unknown"
    return {
        "info": {
            "octave": octave_ver,
            "xeusOctave": xeus_ver,
            "platform": "emscripten-wasm32",
            "channel": channel,
            "packageVersion": PACKAGE_VERSION,
            "wasmBundleVersion": f"{octave_ver}-wasm{bundle_rev}",
        },
        "packages": packages,
    }


def find_xeus_dir(lite_dir: Path) -> Path:
    for cand in (
        lite_dir / "xeus",
        lite_dir / "extensions" / "@jupyterlite" / "xeus" / "static",
    ):
        if cand.is_dir() and any(cand.rglob("*.wasm")):
            return cand
    for wasm_file in lite_dir.rglob("xoctave.wasm"):
        return wasm_file.parent
    raise FileNotFoundError(f"Could not find packed xeus-octave WASM files inside {lite_dir}")


def pack_assets(wasm_prefix: Path, lite_dir: Path, out_dir: Path, channel: str, bundle_rev: int | None = None, mode: str = "full") -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    for child in out_dir.iterdir():
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()
    pkg_dir = out_dir / "package"
    pkg_dir.mkdir(parents=True, exist_ok=True)

    xeus_src = find_xeus_dir(lite_dir)
    copied_rel: list[str] = []
    for src in sorted(xeus_src.rglob("*")):
        if not src.is_file():
            continue
        rel = src.relative_to(xeus_src)
        dest = pkg_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        copied_rel.append(f"package/{rel.as_posix()}")

    bin_dir = wasm_prefix / "bin"
    if bin_dir.is_dir():
        cli_files = sorted(p for p in bin_dir.glob("octave-cli*") if p.is_file())
        if cli_files:
            cli_dir = pkg_dir / "cli"
            cli_dir.mkdir(parents=True, exist_ok=True)
            for cli_src in cli_files:
                dest = cli_dir / cli_src.name
                shutil.copy2(cli_src, dest, follow_symlinks=True)
                copied_rel.append(f"package/cli/{cli_src.name}")
            (cli_dir / "package.json").write_text('{"type":"commonjs"}\n', encoding="utf-8")
            copied_rel.append("package/cli/package.json")

            # The CLI locates its side modules in ../lib and its .m files
            # relative to OCTAVE_HOME. Preserve that layout beside cli/.
            runtime_files = list((wasm_prefix / "lib").glob("*.so*"))
            for directory in ("lib/octave", "share/octave", "libexec/octave"):
                runtime_files.extend((wasm_prefix / directory).rglob("*"))
            for src in sorted(set(runtime_files)):
                if not src.is_file() or src.suffix in {".a", ".la"}:
                    continue
                rel = src.relative_to(wasm_prefix)
                dest = pkg_dir / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest, follow_symlinks=True)
                copied_rel.append(f"package/{rel.as_posix()}")

    rev = int(os.environ.get("WASM_BUNDLE_REV", DEFAULT_BUNDLE_REV)) if bundle_rev is None else int(bundle_rev)
    lock = collect_conda_lock(wasm_prefix, channel, bundle_rev=rev)
    (pkg_dir / "octave-lock.json").write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    copied_rel.append("package/octave-lock.json")

    catalog = {
        "schemaVersion": 1,
        "defaultProfileId": f"xoctave-current-{mode}",
        "profiles": [
            {
                "id": f"xoctave-current-{mode}",
                "spec": f"xoctave:{lock['info']['octave']}:{mode}",
                "engine": "xoctave",
                "label": f"GNU Octave {lock['info']['octave']} (xeus-octave {lock['info']['xeusOctave']})",
                "octaveVersion": lock["info"]["octave"],
                "xeusOctaveVersion": lock["info"]["xeusOctave"],
                "buildMode": mode,
                "channel": channel,
                "appBasePath": "./app",
                "isDefault": True,
                "supportsJupyterLite": True,
            }
        ],
    }
    (pkg_dir / "catalog.json").write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8")
    copied_rel.append("package/catalog.json")

    files_manifest = {}
    total_bytes = 0
    for rel_str in sorted(set(copied_rel)):
        nbytes, digest = sha256_file(out_dir / rel_str)
        total_bytes += nbytes
        files_manifest[rel_str] = {"bytes": nbytes, "hash": digest}

    manifest = {
        "version": lock["info"]["wasmBundleVersion"],
        "packageVersion": PACKAGE_VERSION,
        "octaveVersion": lock["info"]["octave"],
        "xeusOctaveVersion": lock["info"]["xeusOctave"],
        "channel": channel,
        "totalBytes": total_bytes,
        "fileCount": len(files_manifest),
        "files": files_manifest,
    }
    (out_dir / "runtime-assets.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"Packed GNU Octave {manifest['octaveVersion']} WASM bundle: "
        f"{manifest['fileCount']} files, {total_bytes / (1024 * 1024):.2f} MiB"
    )
    return manifest



def register_extra_profiles(out_dir: Path, extra_profiles: list[dict]) -> dict:
    """Merge additional built Octave version profiles into package/catalog.json & runtime-assets.json."""
    pkg_dir = out_dir / "package"
    cat_path = pkg_dir / "catalog.json"
    catalog = json.loads(cat_path.read_text(encoding="utf-8"))
    existing_ids = {p["id"] for p in catalog["profiles"]}
    for prof in extra_profiles:
        if prof["id"] not in existing_ids:
            catalog["profiles"].append(prof)
            existing_ids.add(prof["id"])
    cat_path.write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8")

    manifest_path = out_dir / "runtime-assets.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    nbytes, digest = sha256_file(cat_path)
    manifest["files"]["package/catalog.json"] = {"bytes": nbytes, "hash": digest}
    for file in sorted((out_dir / "profiles").rglob("*")):
        if file.is_file():
            size, digest = sha256_file(file)
            manifest["files"][file.relative_to(out_dir).as_posix()] = {"bytes": size, "hash": digest}
    manifest["fileCount"] = len(manifest["files"])
    manifest["totalBytes"] = sum(ref["bytes"] for ref in manifest["files"].values())
    manifest["profileCount"] = len(catalog["profiles"])
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return catalog


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--wasm-prefix", required=True, type=Path)
    parser.add_argument("--lite-dir", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--channel", default="https://prefix.dev/emscripten-forge/6x")
    parser.add_argument("--bundle-rev", type=int, default=None)
    parser.add_argument("--mode", choices=("full", "channel"), default="full")
    args = parser.parse_args()
    pack_assets(args.wasm_prefix, args.lite_dir, args.out_dir, args.channel, bundle_rev=args.bundle_rev, mode=args.mode)


if __name__ == "__main__":
    main()
