#!/usr/bin/env python3
"""Unit tests for scripts/pack-assets.py, scripts/resolve-packages.py, and scripts/patch-octave-recipe.py."""
import hashlib
import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


packer = load_module("pack_assets", "scripts/pack-assets.py")
resolver = load_module("resolve_packages", "scripts/resolve-packages.py")
patcher = load_module("patch_octave_recipe", "scripts/patch-octave-recipe.py")


class BuildScriptsTests(unittest.TestCase):
    def test_packs_manifest_sha256_and_preserves_bind_mount_inode(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            prefix = base / "prefix"
            (prefix / "conda-meta").mkdir(parents=True)
            (prefix / "conda-meta" / "octave-11.3.0.json").write_text(
                json.dumps({"name": "octave", "version": "11.3.0", "license": "GPL-3.0-or-later"}),
                encoding="utf-8",
            )
            (prefix / "conda-meta" / "xeus-octave-0.7.0.json").write_text(
                json.dumps({"name": "xeus-octave", "version": "0.7.0", "license": "GPL-3.0-or-later"}),
                encoding="utf-8",
            )

            lite = base / "lite"
            xeus_dir = lite / "xeus" / "envs" / "xeus-octave"
            xeus_dir.mkdir(parents=True)
            wasm_bytes = b"\x00asm\x01\x00\x00\x00"
            (xeus_dir / "xoctave.wasm").write_bytes(wasm_bytes)
            (xeus_dir / "xoctave.js").write_text("export default function() {}", encoding="utf-8")

            out_dir = base / "dist-wasm"
            out_dir.mkdir()
            (out_dir / "stale.txt").write_text("old", encoding="utf-8")
            inode_before = out_dir.stat().st_ino

            manifest = packer.pack_assets(
                wasm_prefix=prefix,
                lite_dir=lite,
                out_dir=out_dir,
                channel="https://prefix.dev/emscripten-forge/6x",
            )

            self.assertEqual(manifest["octaveVersion"], "11.3.0")
            self.assertEqual(manifest["xeusOctaveVersion"], "0.7.0")
            self.assertEqual(manifest["version"], "11.3.0-wasm1")
            ref = manifest["files"]["package/envs/xeus-octave/xoctave.wasm"]
            self.assertEqual(ref["bytes"], len(wasm_bytes))
            self.assertEqual(ref["hash"], hashlib.sha256(wasm_bytes).hexdigest())
            self.assertIn("package/octave-lock.json", manifest["files"])
            self.assertFalse((out_dir / "stale.txt").exists())
            self.assertEqual(out_dir.stat().st_ino, inode_before)

    def test_resolves_cpp_libs_and_forge_packages_from_repodata(self):
        available = {"xeus-octave", "octave", "fftw", "hdf5", "pcre2", "octave-signal", "octave-control", "numpy"}
        res = resolver.resolve_spec_lists(available, include_forge=True, extra_packages=["octave-image"])
        self.assertEqual(res["cppLibs"], ["fftw", "hdf5"])
        self.assertNotIn("pcre2", res["installSpecs"])
        self.assertEqual(res["forgePackages"], ["octave-control", "octave-signal"])
        self.assertEqual(
            res["installSpecs"],
            ["xeus-octave", "fftw", "hdf5", "octave-control", "octave-signal", "octave-image"],
        )

    def test_patches_octave_recipe_to_enable_fftw_and_cpp_libs(self):
        with tempfile.TemporaryDirectory() as tmp:
            rdir = Path(tmp)
            (rdir / "recipe.yaml").write_text(
                "requirements:\n  host:\n    - openblas\n  run:\n    - openblas\n",
                encoding="utf-8",
            )
            (rdir / "build.sh").write_text(
                "./configure --without-fftw3 --without-fftw3f --disable-dl\n",
                encoding="utf-8",
            )
            summary = patcher.patch_recipe_dir(rdir, ["fftw", "hdf5"])
            self.assertEqual(summary["addedLibraries"], ["fftw", "hdf5"])
            yaml_out = (rdir / "recipe.yaml").read_text(encoding="utf-8")
            self.assertIn("- fftw", yaml_out)
            self.assertIn("- hdf5", yaml_out)
            sh_out = (rdir / "build.sh").read_text(encoding="utf-8")
            self.assertNotIn("--without-fftw3", sh_out)
            self.assertIn("--with-fftw3", sh_out)
            self.assertIn("--with-fftw3f", sh_out)
            self.assertIn("--with-hdf5", sh_out)
            self.assertIn("--enable-dl", sh_out)

    def test_adds_missing_run_requirements_before_run_exports(self):
        upstream = (
            "requirements:\n"
            "  build:\n  - make\n"
            "  host:\n  - arpack-static\n  - hdf5 >=1.14\n"
            "  run_exports:\n  - ${{ pin_subpackage('octave') }}\n"
            "tests:\n- script: generic-testing\n"
            "  requirements:\n    run:\n    - hdf5\n"
        )
        expected = upstream.replace(
            "  host:\n", "  host:\n  - fftw\n"
        ).replace("  run_exports:\n", "  run:\n  - fftw\n  - hdf5\n  run_exports:\n")
        patched = patcher.add_runtime_requirements(upstream, ["fftw", "hdf5"])
        self.assertEqual(patched, expected)
        self.assertEqual(patcher.add_runtime_requirements(patched, ["fftw", "hdf5"]), patched)

    def test_host_and_run_requirements_are_independent(self):
        upstream = (
            "requirements:\n  host:\n    - openblas\n"
            "  run:\n    - hdf5 >=1.14\n"
            "  run_exports:\n    - octave\n"
        )
        expected = upstream.replace("  host:\n", "  host:\n    - hdf5\n")
        self.assertEqual(patcher.add_runtime_requirements(upstream, ["hdf5"]), expected)
        upstream = upstream.replace("    - openblas", "    - hdf5").replace("    - hdf5 >=1.14", "    - openblas")
        expected = upstream.replace("  run:\n", "  run:\n    - hdf5\n")
        self.assertEqual(patcher.add_runtime_requirements(upstream, ["hdf5"]), expected)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for CLI loader tests")
    def test_cli_loader_resolves_relocated_octave_and_dependency_libraries(self):
        with tempfile.TemporaryDirectory(prefix="octave relocation ") as tmp:
            base = Path(tmp)
            recipe = base / "recipe"
            recipe.mkdir()
            (recipe / "recipe.yaml").write_text("requirements:\n  host:\n  - arpack-static\n")
            build = recipe / "build.sh"
            build.write_text("emconfigure ../configure --without-hdf5 --disable-dl\n")
            pre = recipe / "pre.js"
            pre.write_text(
                "var Module = {\n"
                "  locateFile(path, prefix) {\n"
                "    if (path.endsWith('.so'))\n"
                "      return prefix + '../lib/octave/${PKG_VERSION}/' + path;\n"
                "    return prefix + path;\n"
                "  },\n  preRun: [() => {}]\n};\n"
            )
            patcher.patch_recipe_dir(recipe, ["hdf5"])
            snapshot = {p.name: p.read_text() for p in recipe.iterdir()}
            patcher.patch_recipe_dir(recipe, ["hdf5"])
            self.assertEqual({p.name: p.read_text() for p in recipe.iterdir()}, snapshot)
            self.assertIn("../configure --with-hdf5 --enable-dl", build.read_text())
            self.assertNotIn("--without-hdf5", build.read_text())

            prefix = base / "test_run_env"
            bin_dir = prefix / "bin"
            bin_dir.mkdir(parents=True)
            lib_dir = prefix / "lib"
            octave_dir = lib_dir / "octave" / "11.3.0"
            octave_dir.mkdir(parents=True)
            for name in ("liboctave.so", "liboctinterp.so", "liboctmex.so"):
                (octave_dir / name).touch()
            for name in ("libhdf5.so", "libfftw3.so", "libglpk.so"):
                (lib_dir / name).touch()
            script = bin_dir / "loader.cjs"
            script.write_text(pre.read_text().replace("${PKG_VERSION}", "11.3.0") + """
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const prefix = __dirname + '/';
for (const name of ['liboctave.so', 'liboctinterp.so', 'liboctmex.so']) {
  const located = Module.locateFile(name, prefix);
  assert.equal(path.resolve(located), path.resolve(prefix, '../lib/octave/11.3.0', name));
  assert.ok(fs.existsSync(located));
}
for (const name of ['libhdf5.so', 'libfftw3.so', 'libglpk.so']) {
  const located = Module.locateFile(name, prefix);
  assert.equal(path.resolve(located), path.resolve(prefix, '../lib', name));
  assert.ok(fs.existsSync(located));
}
assert.equal(Module.locateFile('octave-cli.wasm', prefix), prefix + 'octave-cli.wasm');
assert.equal(Module.preRun.length, 1);
""")
            subprocess.run(["node", str(script)], check=True, cwd=base)


if __name__ == "__main__":
    unittest.main()
