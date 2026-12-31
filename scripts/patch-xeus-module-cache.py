#!/usr/bin/env python3
"""Work around JupyterLite-Xeus 7.x and 8.0.0 Coincident module-cache and wait races."""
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
AFFECTED_VERSIONS = {"7.0.0", "7.1.0", "7.1.1", "7.1.2", "8.0.0"}
CALL = re.compile(
    r"Promise\s*\.\s*resolve\s*\(\s*"
    r"(?P<rpc>this\s*\.\s*remoteKernel\s*\.\s*getWasmModule\s*\(\s*\))\s*\)"
)
GUARD = "globalThis.crossOriginIsolated?void 0:"
PATCHED = re.compile(
    r"Promise\s*\.\s*resolve\s*\(\s*globalThis\.crossOriginIsolated\?void 0:"
    r"this\s*\.\s*remoteKernel\s*\.\s*getWasmModule\s*\(\s*\)\s*\)"
)


# Coincident 1.x assumes Atomics.waitAsync(...).value is always a Promise.
# A fast reply can instead produce {async: false, value: "not-equal"}.
# The synchronous worker path deliberately returns a synchronous thenable;
# converting every wait to a Promise would break the filesystem and stdin.
# These are the two waits in Coincident's request/reply transaction.
IDENT = r"[A-Za-z_$][\w$]*"
WAIT_EXPR = rf"(?P<wait>{IDENT}\s*\(\s*{IDENT}\s*,\s*{IDENT}\s*\))"
WAIT_CALL = re.compile(rf"(?<![\w$.]){WAIT_EXPR}\s*\.value\s*\.then\s*\(")
WAIT_PREFIX = "((r)=>r.async===false?Promise.resolve(r.value):r.value)("
WAIT_SUFFIX = ").then("
WAIT_PATCHED = re.compile(re.escape(WAIT_PREFIX) + WAIT_EXPR + re.escape(WAIT_SUFFIX))
COINCIDENT_MARKERS = ("Possible deadlock if proxy.", "Unsupported action:")


def patch_wait_race(text: str, path: Path) -> tuple[str, int, int]:
    if not all(marker in text for marker in COINCIDENT_MARKERS):
        return text, 0, 0

    calls = list(WAIT_CALL.finditer(text))
    patched = list(WAIT_PATCHED.finditer(text))
    # Match the same wait helper and arguments at both transaction sites.
    # Refuse to guess if a future webpack bundle changes the protocol.
    sites = calls + patched
    if len(sites) != 2 or len({re.sub(r"\s+", "", site["wait"]) for site in sites}) != 1:
        raise RuntimeError(
            f"Unexpected Coincident wait sites in {path}: {len(sites)} (expected 2 matching sites)"
        )

    revised = WAIT_CALL.sub(lambda match: f"{WAIT_PREFIX}{match['wait']}{WAIT_SUFFIX}", text)
    return revised, len(calls), len(patched)


def patch_extension(extension: Path) -> int:
    metadata = json.loads((extension / "package.json").read_text(encoding="utf-8"))
    if metadata.get("name") != "@jupyterlite/xeus-extension":
        raise ValueError(f"Not the JupyterLite-Xeus extension: {extension}")
    version = metadata["version"]
    if version not in AFFECTED_VERSIONS:
        print(f"JupyterLite-Xeus {version}: Coincident workarounds not required for this version")
        return 0

    updates: list[tuple[Path, str]] = []
    already_patched = 0
    cache_calls = 0
    wait_sites = 0
    for path in sorted((extension / "static").rglob("*.js")):
        text = path.read_text(encoding="utf-8")
        already_patched += len(PATCHED.findall(text))
        revised, count = CALL.subn(lambda match: f"Promise.resolve({GUARD}{match['rpc']})", text)
        cache_calls += count
        revised, wait_count, wait_patched = patch_wait_race(revised, path)
        wait_sites += wait_count + wait_patched
        if count or wait_count:
            updates.append((path, revised))

    if not cache_calls and not already_patched:
        raise RuntimeError(
            f"JupyterLite-Xeus {version}: expected module-cache call not found in {extension / 'static'}"
        )

    if not wait_sites:
        raise RuntimeError(
            f"JupyterLite-Xeus {version}: expected Coincident wait sites not found in {extension / 'static'}"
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
        print(f"JupyterLite-Xeus {version}: Coincident workarounds already applied")
    return len(updates)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extension", type=Path)
    patch_extension(parser.parse_args().extension)
