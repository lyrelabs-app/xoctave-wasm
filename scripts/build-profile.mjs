// scripts/build-profile.mjs
import { execFileSync } from 'node:child_process';

const [script, key, value] = process.argv.slice(2);
execFileSync('bash', [script], { stdio: 'inherit', env: { ...process.env, [key]: value } });
