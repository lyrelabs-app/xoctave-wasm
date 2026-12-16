#!/usr/bin/env python3
"""Patch upstream emscripten-forge octave recipe to enable all available C++ & Fortran libraries."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


CONFIGURE_ENABLE_FLAGS = {
    "fftw": ["--with-fftw3", "--with-fftw3f"],
    "hdf5": ["--with-hdf5"],
    "glpk": ["--with-glpk"],
    "qhull": ["--with-qhull"],
    "qrupdate": ["--with-qrupdate"],
    "sundials": ["--with-sundials_ida", "--with-sundials_nvecserial"],
    "suitesparse": ["--with-suitesparse"],
    "arpack": ["--with-arpack"],
}


def add_runtime_requirements(yaml_text: str, libraries: list[str]) -> str:
    if not libraries:
        return yaml_text

    # Keep edits inside the package requirements, including indentless YAML lists.
    root = re.search(r"^requirements:[ \t]*\n", yaml_text, re.M)
    if root is None:
        raise ValueError("Missing package requirements in Octave recipe")
    tail = yaml_text[root.end():]
    next_root = re.search(r"^[A-Za-z_][\w-]*:", tail, re.M)
    end = root.end() + (next_root.start() if next_root else len(tail))
    block = yaml_text[root.end():end]
    host = re.search(r"^([ \t]+)host:[ \t]*\n", block, re.M)
    if host is None:
        raise ValueError("Missing host requirements in Octave recipe")
    indent = host.group(1)
    host_item = re.match(r"([ \t]*)-[ \t]+", block[host.end():])
    default_item_indent = host_item.group(1) if host_item else indent + "  "
    sibling = re.compile(rf"^{re.escape(indent)}[A-Za-z_][\w-]*:", re.M)

    for section in ("host", "run"):
        match = re.search(rf"^{re.escape(indent)}{section}:[ \t]*\n", block, re.M)
        if match is None:
            if section == "host" or re.search(rf"^{re.escape(indent)}{section}:", block, re.M):
                raise ValueError(f"Unsupported {section} requirements in Octave recipe")
            # Add run beside host, before run_exports or the next mapping key.
            host = re.search(rf"^{re.escape(indent)}host:[ \t]*\n", block, re.M)
            following = sibling.search(block, host.end())
            pos = following.start() if following else len(block)
            if pos and block[pos - 1] != "\n":
                block = block[:pos] + "\n" + block[pos:]
                pos += 1
            block = block[:pos] + f"{indent}run:\n" + block[pos:]
            match = re.search(rf"^{re.escape(indent)}run:[ \t]*\n", block, re.M)
        pos = match.end()
        following = sibling.search(block, pos)
        existing = block[pos:following.start() if following else len(block)]
        item = re.search(r"^([ \t]*)-[ \t]+", existing, re.M)
        item_indent = item.group(1) if item else default_item_indent
        additions = [
            f"{item_indent}- {lib}\n"
            for lib in libraries
            if not re.search(
                rf"^{re.escape(item_indent)}-[ \t]+{re.escape(lib)}(?=[ \t=<>!#\n]|$)",
                existing, re.M,
            )
        ]
        block = block[:pos] + "".join(additions) + block[pos:]
    return yaml_text[:root.end()] + block + yaml_text[end:]


def patch_cli_loader(pre_js: Path) -> None:
    text = pre_js.read_text(encoding="utf-8")
    old = """    if (path.endsWith('.so'))
      return prefix + '../lib/octave/${PKG_VERSION}/' + path;"""
    new = """    if (path.endsWith('.so')) {
      const octavePath = prefix + '../lib/octave/${PKG_VERSION}/' + path;
      if (typeof process !== 'undefined' && process.versions?.node) {
        const fs = require('node:fs');
        if (!fs.existsSync(octavePath))
          return prefix + '../lib/' + path;
      }
      return octavePath;
    }"""
    if new in text:
        return
    if old not in text:
        raise ValueError(f"Unrecognized Octave CLI locateFile implementation in {pre_js}")
    pre_js.write_text(text.replace(old, new, 1), encoding="utf-8")


def patch_recipe_dir(recipe_dir: Path, available_cpp_libs: list[str]) -> dict:
    recipe_yaml = recipe_dir / "recipe.yaml"
    build_sh = recipe_dir / "build.sh"
    if not recipe_yaml.is_file():
        raise FileNotFoundError(f"Missing recipe.yaml in {recipe_dir}")

    yaml_text = recipe_yaml.read_text(encoding="utf-8")
    libs_to_add = list(dict.fromkeys(lib for lib in available_cpp_libs if lib in CONFIGURE_ENABLE_FLAGS))
    yaml_text = add_runtime_requirements(yaml_text, libs_to_add)

    pre_js = recipe_dir / "pre.js"
    if libs_to_add and pre_js.is_file():
        patch_cli_loader(pre_js)

    recipe_yaml.write_text(yaml_text, encoding="utf-8")

    enabled_flags: list[str] = []
    if build_sh.is_file():
        sh_text = build_sh.read_text(encoding="utf-8")
        for lib in libs_to_add:
            # Remove any --without-<lib>* flags from configure invocation
            sh_text = re.sub(
                rf"^[ \t]*--without-{re.escape(lib)}[a-zA-Z0-9_-]*[ \t]*\\[ \t]*\n",
                "", sh_text, flags=re.M,
            )
            sh_text = re.sub(rf"[ \t]+--without-{re.escape(lib)}[a-zA-Z0-9_-]*", "", sh_text)
            for flag in CONFIGURE_ENABLE_FLAGS[lib]:
                if flag not in sh_text:
                    enabled_flags.append(flag)

        # Ensure dynamic .oct C++ module loading is enabled
        sh_text = sh_text.replace("--disable-dl", "--enable-dl")
        if "--enable-dl" not in sh_text:
            enabled_flags.append("--enable-dl")

        if enabled_flags:
            flags_str = " ".join(enabled_flags)
            sh_text, count = re.subn(
                r"(?<![\w./-])(?:\.\./|\./)configure(?=[ \t\n])",
                lambda match: f"{match.group(0)} {flags_str}", sh_text, count=1,
            )
            if not count:
                raise ValueError(f"Missing configure invocation in {build_sh}")
        build_sh.write_text(sh_text, encoding="utf-8")

    summary = {"addedLibraries": libs_to_add, "addedConfigureFlags": enabled_flags}
    print(f"Patched Octave recipe in {recipe_dir}: {json.dumps(summary)}")
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--recipe-dir", required=True, type=Path)
    parser.add_argument("--libs", nargs="*", default=list(CONFIGURE_ENABLE_FLAGS.keys()))
    args = parser.parse_args()
    patch_recipe_dir(args.recipe_dir, args.libs)


if __name__ == "__main__":
    main()
