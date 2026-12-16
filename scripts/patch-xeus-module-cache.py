#!/usr/bin/env python3
"""Work around the JupyterLite-Xeus 7.x Coincident module-cache regression."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

# Upstream PR 382 added module caching but omitted getWasmModule from
# coincident.worker.ts. Coincident 1.x also JSON-serializes RPC results, so a
# WebAssembly.Module cannot be returned through that transport. Comlink can
# structured-clone the module and retains the upstream cache optimization.
AFFECTED_VERSIONS = {"7.0.0", "7.1.0", "7.1.1", "7.1.2"}
CALL = re.compile(
    r"Promise\s*\.\s*resolve\s*\(\s*"
    r"(?P<rpc>this\s*\.\s*remoteKernel\s*\.\s*getWasmModule\s*\(\s*\))\s*\)"
)
GUARD = "globalThis.crossOriginIsolated?void 0:"
PATCHED = re.compile(
    r"Promise\s*\.\s*resolve\s*\(\s*globalThis\.crossOriginIsolated\?void 0:"
    r"this\s*\.\s*remoteKernel\s*\.\s*getWasmModule\s*\(\s*\)\s*\)"
)


def patch_extension(extension: Path) -> int:
    metadata = json.loads((extension / "package.json").read_text(encoding="utf-8"))
    if metadata.get("name") != "@jupyterlite/xeus-extension":
        raise ValueError(f"Not the JupyterLite-Xeus extension: {extension}")
    version = metadata["version"]
    if version not in AFFECTED_VERSIONS:
        print(f"JupyterLite-Xeus {version}: module-cache workaround not required for this version")
        return 0

    updates: list[tuple[Path, str]] = []
    already_patched = 0
    for path in sorted((extension / "static").rglob("*.js")):
        text = path.read_text(encoding="utf-8")
        already_patched += len(PATCHED.findall(text))
        revised, count = CALL.subn(lambda match: f"Promise.resolve({GUARD}{match['rpc']})", text)
        if count:
            updates.append((path, revised))

    if not updates and not already_patched:
        raise RuntimeError(
            f"JupyterLite-Xeus {version}: expected module-cache call not found in {extension / 'static'}"
        )

    for path, revised in updates:
        # Replace rather than write through conda's hard links into its package cache.
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
            tmp.write(revised)
            tmp_path = Path(tmp.name)
        tmp_path.chmod(path.stat().st_mode & 0o777)
        tmp_path.replace(path)
        print(f"JupyterLite-Xeus {version}: patched {path.name}")
    if not updates:
        print(f"JupyterLite-Xeus {version}: module-cache workaround already applied")
    return len(updates)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extension", type=Path)
    patch_extension(parser.parse_args().extension)
