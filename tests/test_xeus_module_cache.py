"""Regression tests for the cross-origin-isolated Xeus worker transport."""
import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "patch_xeus_module_cache", ROOT / "scripts/patch-xeus-module-cache.py"
)
patcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patcher)


class XeusModuleCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.extension = Path(self.tmp.name)
        (self.extension / "static").mkdir()
        self.metadata = self.extension / "package.json"
        self.metadata.write_text(json.dumps({
            "name": "@jupyterlite/xeus-extension", "version": "7.1.2"
        }))
        self.bundle = self.extension / "static/123.js"

    @unittest.skipUnless(shutil.which("node"), "Node.js is required")
    def test_preserves_comlink_cache_and_skips_coincident_rpc(self):
        # Same call as upstream, with a real WebAssembly.Module on the Comlink path.
        source = """
const assert = require('node:assert/strict');
const moduleObject = new WebAssembly.Module(Uint8Array.of(0,97,115,109,1,0,0,0));
let calls = 0;
class Kernel {
  remoteKernel = { getWasmModule() {
    calls++;
    if (globalThis.crossOriginIsolated) throw new Error('Unsupported action: getWasmModule');
    return Promise.resolve(moduleObject);
  }};
  initialize() { return Promise.resolve(this.remoteKernel.getWasmModule()); }
}
(async () => {
  globalThis.crossOriginIsolated = true;
  assert.equal(await new Kernel().initialize(), undefined);
  assert.equal(calls, 0);
  globalThis.crossOriginIsolated = false;
  assert.equal(await new Kernel().initialize(), moduleObject);
  assert.equal(calls, 1);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
        self.bundle.write_text(source)
        self.assertEqual(patcher.patch_extension(self.extension), 1)
        subprocess.run(["node", str(self.bundle)], check=True)
        patched = self.bundle.read_bytes()
        self.assertEqual(patcher.patch_extension(self.extension), 0)
        self.assertEqual(self.bundle.read_bytes(), patched)

    def test_minified_and_unminified_calls_and_unrelated_code(self):
        self.bundle.write_text('Promise.resolve( this.remoteKernel.getWasmModule() );')
        other = self.extension / 'static/other.js'
        other.write_text('class Worker { getWasmModule(){return this.wasmModule} }')
        self.assertEqual(patcher.patch_extension(self.extension), 1)
        self.assertIn('globalThis.crossOriginIsolated?void 0:', self.bundle.read_text())
        self.assertEqual(other.read_text(), 'class Worker { getWasmModule(){return this.wasmModule} }')

    def test_missing_call_fails_for_affected_version(self):
        self.bundle.write_text('const other = true;')
        with self.assertRaisesRegex(RuntimeError, 'expected module-cache call not found'):
            patcher.patch_extension(self.extension)

    def test_other_versions_unchanged(self):
        self.metadata.write_text(json.dumps({
            'name': '@jupyterlite/xeus-extension', 'version': '7.2.0'
        }))
        self.bundle.write_text('Promise.resolve(this.remoteKernel.getWasmModule())')
        self.assertEqual(patcher.patch_extension(self.extension), 0)
        self.assertEqual(self.bundle.read_text(), 'Promise.resolve(this.remoteKernel.getWasmModule())')


if __name__ == '__main__':
    unittest.main()
