// tests/browser-smoke.mjs
// Stage 2 CI gate: serves dist-pages/, launches headless Playwright Chromium,
// verifies landing page, REPL route, linear algebra + sparse C++ libraries, and FFTW3.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdir } from 'node:fs/promises';
import { resolve } from 'node:path';
import { chromium } from 'playwright';

const siteDir = resolve(process.argv[2] || 'dist-pages');
const artifactDir = resolve(process.argv[3] || 'test-artifacts');
const port = Number(process.env.SMOKE_PORT || 8189);
const baseUrl = `http://127.0.0.1:${port}`;

await mkdir(artifactDir, { recursive: true });

const server = spawn(process.platform === 'win32' ? 'python' : 'python3', ['scripts/serve.py', '--dir', siteDir, '--port', String(port)], {
    stdio: ['ignore', 'pipe', 'pipe'],
});

await new Promise((res, rej) => {
    const timer = setTimeout(() => rej(new Error('Static server did not start in time')), 15_000);
    server.stdout.on('data', (chunk) => {
        if (String(chunk).includes('Serving')) {
            clearTimeout(timer);
            res();
        }
    });
    server.on('exit', (code) => {
        clearTimeout(timer);
        rej(new Error(`Static server exited with code ${code}`));
    });
});

let browser;
try {
    browser = await chromium.launch({ headless: true });
    const context = await browser.newContext({ viewport: { width: 1400, height: 920 } });
    const page = await context.newPage();

    const fatalErrors = [];
    page.on('pageerror', (err) => fatalErrors.push(`pageerror on ${page.url()}: ${err.stack || err.message}`));
    page.on('console', (msg) => {
        const text = msg.text();
        if (msg.type() === 'error' && /CompileError|LinkError|RuntimeError|Aborted/i.test(text)) {
            fatalErrors.push(`console.error: ${text}`);
        }
    });

    // 1. Landing page + SHA-256 manifest bar
    await page.goto(`${baseUrl}/`, { waitUntil: 'domcontentloaded', timeout: 60_000 });
    await page.waitForFunction(
        () => document.getElementById('meta-status')?.textContent?.includes('SHA-256 manifest'),
        undefined, { timeout: 30_000 },
    );
    await page.screenshot({ path: resolve(artifactDir, 'smoke-landing.png') });
    console.log('[PASS] Landing page & runtime-assets.json verified.');

    // 2. REPL route returns HTTP 200 and mounts console shell
    const replResp = await page.goto(`${baseUrl}/app/repl/index.html?kernel=xoctave&toolbar=1`, {
        waitUntil: 'domcontentloaded',
        timeout: 60_000,
    });
    assert.equal(replResp?.status(), 200, 'REPL page must return HTTP 200');
    await page.locator('.jp-CodeConsole').first().waitFor({ state: 'visible', timeout: 90_000 });
    await page.screenshot({ path: resolve(artifactDir, 'smoke-repl.png') });
    console.log('[PASS] Live Octave REPL route loaded cleanly.');

    // 3. Execute 01_linear_algebra.ipynb in xoctave WASM kernel
    await page.goto(`${baseUrl}/app/notebooks/index.html?path=01_linear_algebra.ipynb`, {
        waitUntil: 'domcontentloaded',
        timeout: 60_000,
    });
    const codeCell = page.locator('.jp-CodeCell').first();
    await codeCell.waitFor({ state: 'visible', timeout: 90_000 });
    await page.waitForTimeout(4_000);
    await codeCell.click();
    await page.keyboard.press('Shift+Enter');

    const outputLocator = page.locator('.jp-OutputArea-output');
    try {
        await outputLocator.filter({ hasText: 'OCTAVE_SMOKE_OK' }).first().waitFor({
            state: 'visible',
            timeout: 120_000,
        });
    } catch {
        await codeCell.click();
        await page.keyboard.press('Shift+Enter');
        await outputLocator.filter({ hasText: 'OCTAVE_SMOKE_OK' }).first().waitFor({
            state: 'visible',
            timeout: 120_000,
        });
    }

    const combined = (await outputLocator.allInnerTexts()).join('\n');
    assert.match(combined, /OCTAVE_SMOKE_OK/);
    assert.match(combined, /Solution x = \[4\.910714, 4\.642857, 3\.660714\]/);
    await page.screenshot({ path: resolve(artifactDir, 'smoke-notebook.png') });
    console.log('[PASS] Chromium execution of xoctave WASM succeeded with exact output.');

    await page.goto(`${baseUrl}/app/notebooks/index.html?path=03_fft_spectrum.ipynb`, {
        waitUntil: 'domcontentloaded', timeout: 60_000,
    });
    const fftCell = page.locator('.jp-CodeCell').first();
    await fftCell.waitFor({ state: 'visible', timeout: 90_000 });
    const fftOutput = page.locator('.jp-OutputArea-output').filter({ hasText: 'OCTAVE_FFT_OK' }).first();
    await page.waitForTimeout(4_000);
    await fftCell.click();
    await page.keyboard.press('Shift+Enter');
    try {
        await fftOutput.waitFor({ state: 'visible', timeout: 120_000 });
    } catch {
        await fftCell.click();
        await page.keyboard.press('Shift+Enter');
        await fftOutput.waitFor({ state: 'visible', timeout: 120_000 });
    }
    await page.screenshot({ path: resolve(artifactDir, 'smoke-fft.png') });
    assert.equal(fatalErrors.length, 0, `Browser fatal WASM errors:\n${fatalErrors.join('\n')}`);
    console.log('[PASS] Chromium FFT round-trip and spectrum verified.');
} finally {
    if (browser) await browser.close();
    server.kill('SIGTERM');
}
