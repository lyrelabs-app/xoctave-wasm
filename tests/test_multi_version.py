#!/usr/bin/env python3
"""Tests for backward-compatible multi-version matrix support, catalog.json & TeXlyre example layout in xoctave-wasm."""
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


resolver = load_module("resolve_packages", "scripts/resolve-packages.py")
packer = load_module("pack_assets", "scripts/pack-assets.py")


class OctaveMultiVersionCompatTests(unittest.TestCase):
    def test_default_profile_selects_current_xoctave_full(self):
        matrix = resolver.resolve_matrix(["xoctave:current:full"])
        self.assertEqual(matrix["defaultProfileId"], "xoctave-current-full")
        self.assertTrue(matrix["profiles"][0]["isDefault"])
        self.assertTrue(matrix["profiles"][0]["buildFromSource"])

    def test_resolves_multi_version_matrix_including_legacy_octave7(self):
        matrix = resolver.resolve_matrix([
            "xoctave:current:full",
            "xoctave:11.3:channel",
            "xoctave:10.3:channel",
            "octave-wasm:7.2.0:minimal",
        ])
        self.assertEqual(len(matrix["profiles"]), 4)
        self.assertEqual(matrix["defaultProfileId"], "xoctave-current-full")
        gh = resolver.to_github_matrix(matrix)
        self.assertEqual(len(gh["include"]), 4)

    def test_pack_assets_emits_catalog_and_supports_extra_profiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            prefix = base / "prefix"
            (prefix / "conda-meta").mkdir(parents=True)
            (prefix / "conda-meta/octave-11.3.0.json").write_text(
                json.dumps({"name": "octave", "version": "11.3.0", "license": "GPL-3.0-or-later"}),
                encoding="utf-8",
            )
            (prefix / "conda-meta/xeus-octave-0.7.0.json").write_text(
                json.dumps({"name": "xeus-octave", "version": "0.7.0", "license": "GPL-3.0-or-later"}),
                encoding="utf-8",
            )
            lite = base / "lite"
            xeus_dir = lite / "xeus/envs/xeus-octave"
            xeus_dir.mkdir(parents=True)
            (xeus_dir / "xoctave.wasm").write_bytes(b"\x00asm\x01\x00\x00\x00")
            (xeus_dir / "xoctave.js").write_text("export default function() {}", encoding="utf-8")

            out_dir = base / "dist-wasm"
            manifest = packer.pack_assets(prefix, lite, out_dir, "https://prefix.dev/emscripten-forge/6x")
            self.assertIn("package/catalog.json", manifest["files"])
            self.assertIn("package/octave-lock.json", manifest["files"])

            updated = packer.register_extra_profiles(
                out_dir,
                [
                    {
                        "id": "octave-wasm-7_2_0-minimal",
                        "engine": "octave-wasm",
                        "octaveVersion": "7.2.0",
                        "buildMode": "minimal",
                        "isDefault": False,
                    }
                ],
            )
            self.assertEqual(len(updated["profiles"]), 2)
            self.assertEqual(updated["defaultProfileId"], "xoctave-current-full")

    def test_texlyre_example_structure_and_sdk_present(self):
        for rel in (
            "src/index.js",
            "src/runner.js",
            "src/engines.js",
            "src/catalog.js",
            "example/github-pages-example/index.html",
            "example/github-pages-example/styles.css",
            "example/github-pages-example/app.js",
            "example/github-pages-example/package.json",
            "scripts/download-assets.mjs",
        ):
            self.assertTrue((ROOT / rel).is_file(), f"Missing {rel}")


    def test_new_version_does_not_conflict_with_v0_1_0_wasm1(self):
        pkg = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
        ex_pkg = json.loads((ROOT / "example/github-pages-example/package.json").read_text(encoding="utf-8"))
        self.assertEqual(pkg["version"], "0.2.0")
        self.assertEqual(ex_pkg["version"], "0.2.0")
        self.assertEqual(packer.DEFAULT_BUNDLE_REV, 2)
        self.assertEqual(packer.PACKAGE_VERSION, "0.2.0")


if __name__ == "__main__":
    unittest.main()
