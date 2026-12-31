#!/usr/bin/env node
// scripts/download-assets.mjs
// TeXlyre-style asset downloader:
//   npx xoctave-wasm download-assets [destination]
// Downloads the latest verified xoctave-wasm-assets.tar.gz + SHA256SUMS from GitHub Releases.
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { createReadStream, createWriteStream, existsSync, mkdirSync, readFileSync, unlinkSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { pipeline } from 'node:stream/promises';

const REPO = process.env.XOCTAVE_RELEASE_REPO || 'lyrelabs-app/xoctave-wasm';
const RELEASE_TAG = process.env.XOCTAVE_RELEASE_TAG || 'latest';
const args = process.argv.slice(2);
const cmd = args[0] === 'download-assets' ? args.slice(1) : args;
const destRoot = resolve(cmd[0] || './public/core');
const targetDir = join(destRoot, 'xoctave');

const baseUrl =
    RELEASE_TAG === 'latest'
        ? `https://github.com/${REPO}/releases/latest/download`
        : `https://github.com/${REPO}/releases/download/${RELEASE_TAG}`;

async function downloadFile(url, outPath) {
    const resp = await fetch(url, { redirect: 'follow' });
    if (!resp.ok) throw new Error(`Failed to download ${url}: HTTP ${resp.status}`);
    await pipeline(resp.body, createWriteStream(outPath));
}

mkdirSync(targetDir, { recursive: true });
const archivePath = join(targetDir, 'xoctave-wasm-assets.tar.gz');
const sumsPath = join(targetDir, 'SHA256SUMS');

console.log(`Downloading xoctave-wasm assets (${RELEASE_TAG}) from ${REPO} -> ${targetDir}`);
await downloadFile(`${baseUrl}/xoctave-wasm-assets.tar.gz`, archivePath);
await downloadFile(`${baseUrl}/SHA256SUMS`, sumsPath);

const filename = archivePath.split(/[\\/]/).pop();
const expected = readFileSync(sumsPath, 'utf8').split(/\r?\n/)
    .map(line => line.trim().split(/\s+/))
    .find(([,name]) => name === filename || name === '*' + filename)?.[0];
if (!expected || !/^[a-f0-9]{64}$/i.test(expected)) throw Error('Missing archive checksum');
const hash = createHash('sha256');
for await (const chunk of createReadStream(archivePath)) hash.update(chunk);
const actual = hash.digest('hex');
if (actual !== expected.toLowerCase()) {
    throw new Error(`SHA-256 verification failed: expected ${expected}, got ${actual}`);
}
console.log(`[PASS] SHA-256 verified (${actual.slice(0, 16)}...)`);

const tar = spawnSync('tar', ['-xzf', archivePath, '-C', targetDir], { stdio: 'inherit' });
if (tar.status !== 0) throw new Error(`tar extraction failed with code ${tar.status}`);
if (existsSync(archivePath)) unlinkSync(archivePath);
console.log(`Ready: ${targetDir}`);
