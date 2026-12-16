"""Regression tests for both Xeus Coincident transport workarounds."""
import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

# The minified 7.1.2 bundles use L(w,C) and H(E,Q), respectively.
# Model their two waits using the actual Node.js Atomics.waitAsync API.
WAIT_FIXTURE = """
const assert = require('node:assert/strict');
const deadlock = 'Possible deadlock if proxy.';
const unsupported = 'Unsupported action:';
const syncResult = {value: {then: callback => callback()}};
const L = (async, sb) => async ? Atomics.waitAsync(sb, 0, 0) : syncResult;
function transaction(a, b, secondPending = false) {
    return L(a,b).value.then(() => {
        if (secondPending) {
            Atomics.store(b, 0, 0);
            setTimeout(() => { Atomics.store(b, 0, 1); Atomics.notify(b, 0); }, 5);
        }
        return L(a,b).value.then(() => 42);
    });
}
(async () => {
    const b = new Int32Array(new SharedArrayBuffer(4));
    Atomics.store(b, 0, 1);
    // Both replies already arrived (native async:false, value:"not-equal").
    assert.deepEqual(Atomics.waitAsync(b, 0, 0), {async: false, value: 'not-equal'});
    const early = transaction(true, b);
    assert.ok(early instanceof Promise);
    assert.equal(await early, 42);
    // First reply pending, second immediate.
    Atomics.store(b, 0, 0);
    const pending = transaction(true, b);
    setTimeout(() => { Atomics.store(b, 0, 1); Atomics.notify(b, 0); }, 5);
    assert.equal(await pending, 42);
    // First immediate, second pending.
    assert.equal(await transaction(true, b, true), 42);
    // Both pending.
    Atomics.store(b, 0, 0);
    const bothPending = transaction(true, b, true);
    setTimeout(() => { Atomics.store(b, 0, 1); Atomics.notify(b, 0); }, 5);
    assert.equal(await bothPending, 42);
    // Workers MUST keep returning values synchronously (not Promises).
    assert.equal(transaction(false, b), 42);
    console.log('COINCIDENT_WAIT_OK');
})().catch(error => { console.error(error); process.exitCode = 1; });
"""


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
        self.wait_bundle = self.extension / "static/4.js"
        self.wait_bundle.write_text(WAIT_FIXTURE)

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
        self.assertEqual(patcher.patch_extension(self.extension), 2)
        subprocess.run(["node", str(self.bundle)], check=True)
        patched = self.bundle.read_bytes()
        self.assertEqual(patcher.patch_extension(self.extension), 0)
        self.assertEqual(self.bundle.read_bytes(), patched)

    def test_minified_and_unminified_calls_and_unrelated_code(self):
        self.bundle.write_text('Promise.resolve( this.remoteKernel.getWasmModule() );')
        other = self.extension / 'static/other.js'
        other.write_text('class Worker { getWasmModule(){return this.wasmModule} }')
        self.assertEqual(patcher.patch_extension(self.extension), 2)
        self.assertIn('globalThis.crossOriginIsolated?void 0:', self.bundle.read_text())
        self.assertEqual(other.read_text(), 'class Worker { getWasmModule(){return this.wasmModule} }')

    def test_missing_call_fails_for_affected_version(self):
        self.bundle.write_text('const other = true;')
        with self.assertRaisesRegex(RuntimeError, 'expected module-cache call not found'):
            patcher.patch_extension(self.extension)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required")
    def test_native_wait_race_and_synchronous_worker(self):
        # Reproduce the original failure without relying on browser timing.
        broken = subprocess.run(["node", str(self.wait_bundle)], capture_output=True, text=True, timeout=10)
        self.assertNotEqual(broken.returncode, 0)
        self.assertIn("value.then is not a function", broken.stderr)

        # Simulate the previous patch restored from the CI cache.
        self.bundle.write_text('Promise.resolve(globalThis.crossOriginIsolated?void 0:this.remoteKernel.getWasmModule())')
        other = self.extension / 'static/654.js'
        other.write_text(WAIT_FIXTURE.replace('const L =', 'const H =').replace('L(a,b)', 'H(a,b)'))
        original = self.bundle.read_bytes()
        self.assertEqual(patcher.patch_extension(self.extension), 2)
        self.assertEqual(self.bundle.read_bytes(), original)
        for path in (self.wait_bundle, other):
            self.assertEqual(len(patcher.WAIT_PATCHED.findall(path.read_text())), 2)
            result = subprocess.run(["node", str(path)], capture_output=True, text=True, check=True, timeout=10)
            self.assertIn("COINCIDENT_WAIT_OK", result.stdout)
        snapshots = [path.read_bytes() for path in (self.wait_bundle, other)]
        self.assertEqual(patcher.patch_extension(self.extension), 0)
        self.assertEqual([path.read_bytes() for path in (self.wait_bundle, other)], snapshots)

    def test_missing_wait_sites_fails_without_partial_changes(self):
        self.wait_bundle.unlink()
        self.bundle.write_text('Promise.resolve(this.remoteKernel.getWasmModule())')
        original = self.bundle.read_bytes()
        with self.assertRaisesRegex(RuntimeError, 'expected Coincident wait sites not found'):
            patcher.patch_extension(self.extension)
        self.assertEqual(self.bundle.read_bytes(), original)

    def test_unexpected_wait_shape_fails_without_partial_changes(self):
        self.bundle.write_text('Promise.resolve(this.remoteKernel.getWasmModule())')
        self.wait_bundle.write_text(WAIT_FIXTURE.replace(
            'return L(a,b).value.then(() => 42)', 'return H(a,b).value.then(() => 42)'
        ))
        original = self.bundle.read_bytes()
        with self.assertRaisesRegex(RuntimeError, 'Unexpected Coincident wait sites'):
            patcher.patch_extension(self.extension)
        self.assertEqual(self.bundle.read_bytes(), original)

    def test_unrelated_wait_calls_remain_untouched(self):
        self.bundle.write_text('Promise.resolve(this.remoteKernel.getWasmModule())')
        other = self.extension / 'static/other.js'
        source = 'L(a,b).value.then(()=>1); L(a,b).value.then(()=>2)'
        other.write_text(source)
        self.assertEqual(patcher.patch_extension(self.extension), 2)
        self.assertEqual(other.read_text(), source)

    def test_other_versions_unchanged(self):
        self.metadata.write_text(json.dumps({
            'name': '@jupyterlite/xeus-extension', 'version': '7.2.0'
        }))
        self.bundle.write_text('Promise.resolve(this.remoteKernel.getWasmModule())')
        self.assertEqual(patcher.patch_extension(self.extension), 0)
        self.assertEqual(self.bundle.read_text(), 'Promise.resolve(this.remoteKernel.getWasmModule())')


if __name__ == '__main__':
    unittest.main()
