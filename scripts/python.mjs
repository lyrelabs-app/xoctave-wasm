// scripts/python.mjs
import { execFileSync } from 'node:child_process';

execFileSync(process.platform === 'win32' ? 'python' : 'python3', process.argv.slice(2), {
    stdio: 'inherit',
});
