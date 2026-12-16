// scripts/verify-node.mjs
// Stage 1 verification: runs emscripten-wasm32 octave-cli directly in Node.js.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, realpathSync } from 'node:fs';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';

const prefix = resolve(process.argv[2] || 'build-work/envs/xeus-octave');
const octaveCli = [join(prefix, 'bin/octave-cli'), join(prefix, 'bin/octave-cli.js')].find((p) =>
    existsSync(p),
);
if (!octaveCli) {
    console.log(`Note: ${prefix}/bin/octave-cli not found; skipping Node CLI check.`);
    process.exit(0);
}

const resolvedCli = realpathSync(octaveCli);
const cliDir = dirname(resolvedCli);

// Ensure Node treats extensionless Emscripten binaries (e.g. octave-cli-11.3.0) as CommonJS
// even when invoked inside a repository whose root package.json sets "type": "module".
await writeFile(join(cliDir, 'package.json'), '{"type":"commonjs"}\n');

const work = await mkdtemp(join(tmpdir(), 'xoctave-node-'));
try {
    await writeFile(
        join(work, 'pid_step.m'),
        `function [u, xi, xd] = pid_step(err, xi, xd, dt, kp, ki, kd, N)
  d_term = (N / (1 + N * dt)) * (kd * err - xd);
  u = kp * err + xi + d_term;
  xi = xi + dt * ki * err;
  xd = xd + dt * d_term;
end
`,
    );
    const smokePath = join(work, 'smoke.m');
    await writeFile(
        smokePath,
        `addpath('${work.replaceAll("'", "''")}');
A = [4, -1, 0; -1, 4, -1; 0, -1, 4];
b = [15; 10; 10];
x = A \\ b;
assert(norm(A * x - b) < 1e-12);
ev = sort(eig(A));
assert(abs(ev(1) - (4 - sqrt(2))) < 1e-10);
[t, y] = ode45(@(t, s) [s(2); -4*s(1) - 1.2*s(2) + 1.0], [0, 5], [0; 0]);
assert(abs(y(end, 1) - 0.25) < 0.015);
Fs = 256; N = 256; tt = (0:N-1)/Fs;
X = abs(fft(1.5*sin(2*pi*12*tt) + 0.8*cos(2*pi*45*tt)))/(N/2);
[~, idx] = sort(X(1:N/2), 'descend');
assert(idx(1) - 1 == 12 && idx(2) - 1 == 45);
dt = 0.01; st = [0; 0]; xi = 0; xd = 0;
rhs = @(s, u) [s(2); -4*s(1) - 1.2*s(2) + u];
for k = 1:500
  [u, xi, xd] = pid_step(1.0 - st(1), xi, xd, dt, 12, 10, 3.5, 50);
  k1 = rhs(st, u); k2 = rhs(st + 0.5*dt*k1, u);
  k3 = rhs(st + 0.5*dt*k2, u); k4 = rhs(st + dt*k3, u);
  st = st + (dt/6)*(k1 + 2*k2 + 2*k3 + k4);
end
assert(abs(st(1) - 1.0) < 0.02);
printf('NODE_OCTAVE_WASM_PASS y5=%.5f\\n', st(1));
`,
    );

    console.log(`Running Node.js WASM smoke test with ${resolvedCli} ...`);
    const res = spawnSync(process.execPath, [resolvedCli, smokePath], {
        cwd: work,
        env: { ...process.env, OCTAVE_HOME: prefix },
        encoding: 'utf8',
        timeout: 120_000,
    });
    if (res.stdout) process.stdout.write(res.stdout);
    if (res.stderr) process.stderr.write(res.stderr);
    assert.equal(res.status, 0, `octave-cli exited with status ${res.status}`);
    assert.match(res.stdout, /NODE_OCTAVE_WASM_PASS/);
    console.log('[PASS] Node.js GNU Octave WASM numerical smoke test passed.');
} finally {
    await rm(work, { recursive: true, force: true });
}
