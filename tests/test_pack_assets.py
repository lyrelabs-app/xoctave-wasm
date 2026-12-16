#!/usr/bin/env python3
"""Unit tests for scripts/pack-assets.py."""
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("pack_assets", ROOT / "scripts" / "pack-assets.py")
packer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packer)


class PackAssetsTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
