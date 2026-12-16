#!/usr/bin/env python3
"""Populate the xeus kernel shared-library map from its WASM dynamic dependencies."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def read_uleb(data: bytes, offset: int) -> tuple[int, int]:
    value = shift = 0
    while offset < len(data):
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7f) << shift
        if not byte & 0x80:
            return value, offset
        shift += 7
        if shift > 35:
            break
    raise ValueError("Invalid WASM unsigned LEB128 value")


def read_name(data: bytes, offset: int) -> tuple[str, int]:
    size, offset = read_uleb(data, offset)
    end = offset + size
    if end > len(data):
        raise ValueError("Truncated WASM name")
    return data[offset:end].decode("utf-8"), end


def read_needed(data: bytes, offset: int = 0) -> list[str]:
    count, offset = read_uleb(data, offset)
    names = []
    for _ in range(count):
        name, offset = read_name(data, offset)
        names.append(name)
    return names


def needed_libraries(path: Path) -> list[str]:
    data = path.read_bytes()
    if data[:8] != b"\0asm\x01\0\0\0":
        raise ValueError(f"Not a WASM module: {path}")
    pos = 8
    while pos < len(data):
        section = data[pos]
        size, start = read_uleb(data, pos + 1)
        pos = start + size
        if pos > len(data):
            raise ValueError(f"Truncated WASM section: {path}")
        if section != 0:
            continue
        name, offset = read_name(data, start)
        if name == "dylink.0":
            while offset < pos:
                kind = data[offset]
                length, payload = read_uleb(data, offset + 1)
                offset = payload + length
                if offset > pos:
                    raise ValueError(f"Truncated dylink subsection: {path}")
                if kind == 2:  # WASM_DYLINK_NEEDED
                    return read_needed(data[payload:offset])
            return []
        if name == "dylink":
            for _ in range(4):  # memory size/alignment and table size/alignment
                _, offset = read_uleb(data, offset)
            return read_needed(data[:pos], offset)
    return []


def patch_kernel_shared(prefix: Path) -> dict[str, str]:
    spec_path = prefix / "share/jupyter/kernels/xoctave/kernel.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    existing = spec.setdefault("metadata", {}).setdefault("shared", {})
    resolved: dict[str, str] = {}
    visiting: set[str] = set()

    def visit(name: str) -> None:
        if name in resolved or name in visiting:
            return
        visiting.add(name)
        if name in existing:
            path = prefix / existing[name]
        else:
            # Upstream libraries are in lib/, while Octave's own libraries
            # and compiled extensions are stored under lib/octave/.
            direct = prefix / "lib" / name
            matches = [direct] if direct.is_file() else sorted(
                (prefix / "lib/octave").rglob(Path(name).name)
            )
            matches = [candidate for candidate in matches if candidate.is_file()]
            if len(matches) != 1:
                raise FileNotFoundError(f"Cannot uniquely locate WASM dependency {name!r}: {matches}")
            path = matches[0]
        if not path.is_file():
            raise FileNotFoundError(f"Missing WASM dependency {name!r}: {path}")
        for dependency in needed_libraries(path):
            visit(dependency)
        resolved[name] = path.relative_to(prefix).as_posix()
        visiting.remove(name)

    for name in existing:
        visit(name)
    for name in needed_libraries(prefix / "bin/xoctave.wasm"):
        visit(name)
    spec["metadata"]["shared"] = resolved
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    print(f"xoctave kernel shared libraries: {', '.join(resolved)}")
    return resolved


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("prefix", type=Path)
    patch_kernel_shared(parser.parse_args().prefix)
