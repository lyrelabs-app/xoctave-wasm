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
    "pcre2": ["--with-pcre2"],
}


def patch_recipe_dir(recipe_dir: Path, available_cpp_libs: list[str]) -> dict:
    recipe_yaml = recipe_dir / "recipe.yaml"
    build_sh = recipe_dir / "build.sh"
    if not recipe_yaml.is_file():
        raise FileNotFoundError(f"Missing recipe.yaml in {recipe_dir}")

    yaml_text = recipe_yaml.read_text(encoding="utf-8")

    # Add missing C++ libraries to host and run requirement blocks in recipe.yaml
    libs_to_add = [lib for lib in available_cpp_libs if lib in CONFIGURE_ENABLE_FLAGS]
    for section in ("host:", "run:"):
        pattern = re.compile(rf"(^\s*{re.escape(section)}\s*\n)", re.M)
        match = pattern.search(yaml_text)
        if not match:
            continue
        insert_pos = match.end()
        # Determine indentation of items under host:/run:
        after = yaml_text[insert_pos:]
        indent_match = re.match(r"^(\s+)-\s+", after)
        indent = indent_match.group(1) if indent_match else "    "
        existing_block = after.split("\n\n", 1)[0]
        additions = []
        for lib in libs_to_add:
            if not re.search(rf"^\s*-\s+{re.escape(lib)}(?:\s|$)", existing_block, re.M):
                additions.append(f"{indent}- {lib}\n")
        if additions:
            yaml_text = yaml_text[:insert_pos] + "".join(additions) + yaml_text[insert_pos:]

    recipe_yaml.write_text(yaml_text, encoding="utf-8")

    enabled_flags: list[str] = []
    if build_sh.is_file():
        sh_text = build_sh.read_text(encoding="utf-8")
        for lib in libs_to_add:
            # Remove any --without-<lib>* flags from configure invocation
            sh_text = re.sub(rf"\s--without-{re.escape(lib)}[a-zA-Z0-9_-]*", "", sh_text)
            for flag in CONFIGURE_ENABLE_FLAGS[lib]:
                if flag not in sh_text:
                    enabled_flags.append(flag)

        # Ensure dynamic .oct C++ module loading is enabled
        sh_text = sh_text.replace("--disable-dl", "--enable-dl")
        if "--enable-dl" not in sh_text:
            enabled_flags.append("--enable-dl")

        if enabled_flags and "./configure" in sh_text:
            flags_str = " ".join(enabled_flags)
            sh_text = sh_text.replace("./configure", f"./configure {flags_str}", 1)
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
