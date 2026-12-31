// scripts/build-docker.mjs
import { execFileSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { resolve } from 'node:path';

const image = 'xoctave-wasm-builder';
const docker = (...args) => execFileSync('docker', args, { stdio: 'inherit' });
docker('build', '-f', 'build/Dockerfile', '-t', image, '.');
const mounts = ['dist-pages', 'dist-wasm'].flatMap(dir => {
    mkdirSync(dir, { recursive: true });
    return ['--volume', resolve(dir) + ':/out/' + dir];
});
docker('run', '--rm', ...mounts, image);
