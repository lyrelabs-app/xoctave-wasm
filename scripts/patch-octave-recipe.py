#!/usr/bin/env python3
"""Patch upstream emscripten-forge octave recipe to enable all available C++ & Fortran libraries."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


CONFIGURE_ENABLE_FLAGS = {
    "fftw": ["--with-fftw3", "--with-fftw3f", "--disable-fftw-threads"],
    "fftw-static": ["--with-fftw3", "--with-fftw3f", "--disable-fftw-threads"],
    "hdf5": ["--with-hdf5"],
    "glpk": ["--with-glpk"],
    "qhull": ["--with-qhull"],
    "qrupdate": ["--with-qrupdate"],
    "sundials": ["--with-sundials_ida", "--with-sundials_nvecserial"],
    "suitesparse": ["--with-" + name for name in (
        "suitesparseconfig", "amd", "camd", "colamd", "ccolamd", "cholmod",
        "cxsparse", "umfpack", "spqr", "klu",
    )],
    "arpack": ["--with-arpack"],
    "arpack-static": ["--with-arpack"],
}


# Static SuiteSparse archives need their transitive link dependencies in the
# configure probes as well as in the final Octave link. Keep actual link checks.
_SPARSE_BASE = "-lamd -lcamd -lcolamd -lccolamd -lsuitesparseconfig"
_SPARSE_BLAS = "-llapack -lblas -lflang_rt.runtime -lm"
_STATIC_SPARSE_LINKS = {
    "cholmod": f"-lcholmod {_SPARSE_BASE} {_SPARSE_BLAS}",
    "umfpack": f"-lumfpack -lcholmod {_SPARSE_BASE} {_SPARSE_BLAS}",
    "spqr": f"-lspqr -lcholmod {_SPARSE_BASE} {_SPARSE_BLAS}",
    "klu": f"-lklu -lbtf -lcholmod {_SPARSE_BASE} {_SPARSE_BLAS}",
}
STATIC_SPARSE_COMPONENTS = {
    "libsuitesparseconfig-static", "libamd-static", "libcamd-static",
    "libcolamd-static", "libccolamd-static", "libcholmod-static",
    "libcxsparse-static", "libumfpack-static", "libspqr-static", "libklu-static",
}
CONFIGURE_ENABLE_FLAGS["suitesparse-static"] = [
    f'--with-{name}="{_STATIC_SPARSE_LINKS[name]}"' if name in _STATIC_SPARSE_LINKS
    else f"--with-{name}"
    for name in (flag.removeprefix("--with-") for flag in CONFIGURE_ENABLE_FLAGS["suitesparse"])
]


def add_runtime_requirements(yaml_text: str, libraries: list[str], *, host_only: list[str] | None = None) -> str:
    if not libraries and not host_only:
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

    for section, section_libs in (("host", [*libraries, *(host_only or [])]), ("run", libraries)):
        if not section_libs:
            continue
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
            for lib in section_libs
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
    libs_to_add = list(dict.fromkeys(lib for lib in available_cpp_libs if lib in CONFIGURE_ENABLE_FLAGS or lib in STATIC_SPARSE_COMPONENTS))
    static_sparse = "suitesparse-static" in libs_to_add or STATIC_SPARSE_COMPONENTS <= set(libs_to_add)
    yaml_text = add_runtime_requirements(
        yaml_text, [lib for lib in libs_to_add if not lib.endswith("-static")],
        host_only=[lib for lib in libs_to_add if lib.endswith("-static")],
    )

    pre_js = recipe_dir / "pre.js"
    if libs_to_add and pre_js.is_file():
        patch_cli_loader(pre_js)

    recipe_yaml.write_text(yaml_text, encoding="utf-8")

    enabled_flags: list[str] = []
    if build_sh.is_file():
        sh_text = build_sh.read_text(encoding="utf-8")
        features = [lib for lib in libs_to_add if lib in CONFIGURE_ENABLE_FLAGS and lib not in STATIC_SPARSE_COMPONENTS]
        if static_sparse:
            features = [lib for lib in features if lib != "suitesparse"]
            if "suitesparse-static" not in features:
                features.append("suitesparse-static")
        for lib in features:
            for flag in CONFIGURE_ENABLE_FLAGS[lib]:
                if flag == "--disable-fftw-threads":
                    sh_text = sh_text.replace("--enable-fftw-threads", flag)
                    if flag not in sh_text and flag not in enabled_flags:
                        enabled_flags.append(flag)
                    continue
                name = flag.split("=", 1)[0].removeprefix("--with-")
                disabled = rf"--without-{re.escape(name)}(?=[\s=]|$)(?:=\S+)?"
                sh_text = re.sub(rf"^[ \t]*{disabled}[ \t]*\\[ \t]*\n", "", sh_text, flags=re.M)
                sh_text = re.sub(rf"[ \t]+{disabled}", "", sh_text)
                sh_text = re.sub(rf"[ \t]+--with-{re.escape(name)}=no(?=\s|$)", "", sh_text)
                if flag not in sh_text and flag not in enabled_flags:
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
        required_macros = []
        if static_sparse or "suitesparse" in libs_to_add:
            required_macros.extend(["UMFPACK", "ARPACK"])
        if "fftw" in libs_to_add or "fftw-static" in libs_to_add:
            required_macros.extend(["FFTW3", "FFTW3F"])
        if required_macros and "# Verify required Octave features" not in sh_text:
            # The upstream build runs configure in _build, then compiles there.
            make = re.search(r"^emmake make --jobs[^\n]*", sh_text, re.M)
            if make:
                gate = (
                    "# Verify required Octave features before compilation.\n"
                    f"for feature in {' '.join(required_macros)}; do\n"
                    '  if ! grep -Eq "^#define HAVE_${feature}[[:space:]]+1$" config.h; then\n'
                    '    echo "ERROR: Octave configure did not enable ${feature}; inspect config.log" >&2\n'
                    '    exit 1\n'
                    '  fi\n'
                    'done\n\n'
                )
                sh_text = sh_text[:make.start()] + gate + sh_text[make.start():]
        build_sh.write_text(sh_text, encoding="utf-8")

    if static_sparse or "suitesparse" in libs_to_add:
        # Test the packaged runtime before building xeus-octave against it.
        marker = 'XOCTAVE_SPARSE_PACKAGE_PASS'
        if marker not in yaml_text and '  - node ${PREFIX}/bin/octave-cli --help\n' in yaml_text:
            sparse_test = (
                '  - node ${PREFIX}/bin/octave-cli --eval "'
                "A=spdiags([-ones(40,1),2*ones(40,1),-ones(40,1)],-1:1,40,40); "
                "assert(abs(eigs(A,1,'sm')-(2-2*cos(pi/41)))<1e-8); "
                f"disp('{marker}')\"\n"
            )
            yaml_text = yaml_text.replace('  - node ${PREFIX}/bin/octave-cli --help\n', '  - node ${PREFIX}/bin/octave-cli --help\n' + sparse_test, 1)
            recipe_yaml.write_text(yaml_text, encoding="utf-8")

    # The CLI symlink resolves to octave-cli-X.Y.Z. Node 26 treats the final
    # version component as an unknown module extension. Keep the test entry
    # beside the Wasm and data files, with the Emscripten loader's module type.
    cli = '${PREFIX}/bin/octave-cli'
    command = f'  - node {cli} '
    if command in yaml_text:
        yaml_text = yaml_text.replace(command, f'  - node {cli}.cjs ')
        yaml_text = yaml_text.replace(
            f'  - node {cli}.cjs ',
            f'  - cp -L {cli} {cli}.cjs\n  - node {cli}.cjs ', 1,
        )
        recipe_yaml.write_text(yaml_text, encoding="utf-8")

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
