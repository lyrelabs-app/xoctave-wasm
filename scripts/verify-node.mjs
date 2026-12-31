// scripts/verify-node.mjs
// Stage 1 verification: runs emscripten-wasm32 octave-cli directly in Node.js
// to verify linear algebra, eigenvalues, SVD, sparse SuiteSparse/ARPACK,
// native FFTW3 (when compiled in), ODE45, PCRE2, and multi-file .m execution.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, realpathSync } from 'node:fs';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';

const prefix = resolve(process.argv[2] || 'build-work/envs/xeus-octave');
const octaveCli = [join(prefix, 'bin/octave-cli'), join(prefix, 'bin/octave-cli.js'), join(prefix, 'cli/octave-cli'), join(prefix, 'cli/octave-cli.js')].find((p) =>
    existsSync(p),
);
if (!octaveCli) {
    throw new Error(`Octave CLI not found in ${prefix}/bin or ${prefix}/cli`);
}

const resolvedCli = realpathSync(octaveCli);
const cliDir = dirname(resolvedCli);
if (!existsSync(join(cliDir, 'package.json'))) {
    await writeFile(join(cliDir, 'package.json'), '{"type":"commonjs"}\n');
}

const requireFftw = process.env.BUILD_FROM_SOURCE === '1';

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

% 1. Dense linear algebra, eigenvalues & SVD (OpenBLAS / LAPACK)
A = [4, -1, 0; -1, 4, -1; 0, -1, 4];
b = [15; 10; 10];
x = A \\ b;
assert(norm(A * x - b) < 1e-12);
ev = sort(eig(A));
assert(abs(ev(1) - (4 - sqrt(2))) < 1e-10);
S = svd(A);
assert(abs(S(1) - (4 + sqrt(2))) < 1e-10);

% 2. Sparse matrix solve (SuiteSparse) & ARPACK eigs
Nsp = 40;
e = ones(Nsp, 1);
L = spdiags([-e, 2*e, -e], -1:1, Nsp, Nsp);
x_sp = L \\ ones(Nsp, 1);
assert(norm(L * x_sp - ones(Nsp, 1)) < 1e-11);
feat = __octave_config_info__('build_features');
if (isfield(feat, 'UMFPACK') && feat.UMFPACK)
  printf('UMFPACK_NATIVE_VERIFIED=1\\n');
else
  assert(${process.env.BUILD_FROM_SOURCE === '0' ? 'true' : 'false'}, 'UMFPACK missing from liboctave');
  printf('UMFPACK_NATIVE_VERIFIED=0\\n');
end
assert(isfield(feat, 'ARPACK') && feat.ARPACK, 'ARPACK missing from liboctave');
if feat.UMFPACK
  [vec, val, flag] = eigs(L, 1, 'sm');
else
  % The channel build lacks shift-invert factorization. Request the smallest algebraic eigenvalue.
  [vec, val, flag] = eigs(L, 1, 'sa');
end
lam_min = val(1,1);
assert(flag == 0 && abs(lam_min - (2-2*cos(pi/(Nsp+1)))) < 1e-8);
assert(norm(L*vec - lam_min*vec) < 1e-8);

% 3. Continuous ODE45 mass-spring-damper
[t, y] = ode45(@(t, s) [s(2); -4*s(1) - 1.2*s(2) + 1.0], [0, 5], [0; 0]);
assert(abs(y(end, 1) - 0.26281276) < 0.001);

% 4. Native FFTW3 double + single precision (when built with --with-fftw3)
if (isfield(feat, 'FFTW3') && feat.FFTW3 && isfield(feat, 'FFTW3F') && feat.FFTW3F)
  Fs = 256; N = 256; tt = (0:N-1)/Fs;
  sig = 1.5*sin(2*pi*12*tt) + 0.8*cos(2*pi*45*tt);
  Y = fft(sig);
  assert(max(abs(real(ifft(Y)) - sig)) < 1e-12);
  X = abs(Y)/(N/2);
  [~, idx] = sort(X(1:N/2), 'descend');
  assert(idx(1) - 1 == 12 && idx(2) - 1 == 45);
  assert(max(abs(ifft(fft(single(sig))) - single(sig))) < 1e-5);
  printf('FFTW3_NATIVE_VERIFIED=1\\n');
else
  assert(${requireFftw ? 'false' : 'true'}, 'Expected FFTW3/FFTW3F in full source build');
  printf('FFTW3_NATIVE_VERIFIED=0\\n');
end

% 5. PCRE2 regular expressions
tok = regexp('octave-11.3.0-wasm', '([0-9]+[.][0-9]+[.][0-9]+)', 'tokens');
assert(strcmp(tok{1}{1}, '11.3.0'));

% 6. Multi-file closed-loop PID + RK4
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
    if (res.error) throw res.error;
    assert.equal(res.status, 0, `octave-cli exited with status ${res.status}`);
    assert.match(res.stdout, /NODE_OCTAVE_WASM_PASS/);
    console.log('[PASS] Node.js GNU Octave WASM numerical smoke test passed.');
} finally {
    await rm(work, { recursive: true, force: true });
}
