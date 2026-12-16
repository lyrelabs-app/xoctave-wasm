#!/usr/bin/env python3
"""Unit tests for scripts/pack-assets.py, scripts/resolve-packages.py, and scripts/patch-octave-recipe.py."""
import hashlib
import importlib.util
import json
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


if __name__ == "__main__":
    unittest.main()
