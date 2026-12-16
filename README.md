# xoctave-wasm

Run genuine [GNU Octave](https://octave.org/) directly in your browser using WebAssembly, powered by [emscripten-forge](https://prefix.dev/channels/emscripten-forge-6x), [xeus-octave](https://github.com/jupyter-xeus/xeus-octave), and [JupyterLite](https://jupyterlite.readthedocs.io/).

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

[Live Demo](https://lyrelabs-app.github.io/xoctave-wasm/) | [Releases & Prebuilt WASM Assets](https://github.com/lyrelabs-app/xoctave-wasm/releases)

## Features

- **Genuine GNU Octave in WebAssembly**: Full Octave interpreter with OpenBLAS, LAPACK, sparse solvers, `ode45`, `fft`, and `.m` script execution — not a JavaScript subset.
- **Zero Server Required**: Executes 100% client-side inside browser Web Workers and deploys as static files (GitHub Pages, Cloudflare Pages, S3, or local HTTP).
- **Interactive Notebooks & Live REPL**: Ships with runnable linear algebra, `ode45` plotting, FFT spectral analysis, multi-file `.m` workspace examples, and an embedded `xoctave` REPL console.
- **Verified Standalone Asset Bundle**: Every build exports `xoctave-wasm-assets.tar.gz`, `runtime-assets.json` (SHA-256 manifest), `octave-lock.json` (exact conda provenance), and `SHA256SUMS` for downstream consumers.
- **Two-Stage CI Verification**: Automatically verified in both Node.js (`octave-cli`) and headless Playwright Chromium before publishing Releases or deploying GitHub Pages.

## Using Prebuilt Assets

Download the latest verified WebAssembly bundle from GitHub Releases:

```bash
mkdir -p xoctave-wasm-assets
curl -fsSLO https://github.com/lyrelabs-app/xoctave-wasm/releases/latest/download/xoctave-wasm-assets.tar.gz
curl -fsSLO https://github.com/lyrelabs-app/xoctave-wasm/releases/latest/download/SHA256SUMS
sha256sum -c SHA256SUMS
tar -xzf xoctave-wasm-assets.tar.gz -C xoctave-wasm-assets
```

Bundle layout:

```text
xoctave-wasm-assets/
├── runtime-assets.json        # SHA-256 digest and byte-size inventory for every file
└── package/
    ├── octave-lock.json       # Exact emscripten-forge package versions, URLs & licenses
    ├── cli/                   # Optional Node.js octave-cli WASM runner
    └── ...                    # empack-packed xoctave.js, xoctave.wasm, and side modules
```

## Building from Source

### Using Docker (zero host setup)

```bash
make build-docker
make serve
# Open http://127.0.0.1:8184
```

### Local Build (Linux / macOS)

Bootstraps a local `micromamba` binary into `build-work/` automatically if not installed:

```bash
make build
make test
make test-node
make serve
```

### Adding Extra Octave Packages

Pass additional `emscripten-forge` packages via `EXTRA_PACKAGES` or the GitHub Actions workflow dispatch input:

```bash
EXTRA_PACKAGES="octave-image" make build
```

## Browser Verification

Run the same headless Playwright Chromium check executed by GitHub Actions:

```bash
npm install
npx playwright install --with-deps chromium
make test-browser
```

This starts `scripts/serve.py`, loads the landing page, verifies `runtime-assets.json`, verifies the live `xoctave` REPL route, executes `01_linear_algebra.ipynb` inside Chromium, asserts exact OpenBLAS/LAPACK numerical output (`[4.910714, 4.642857, 3.660714]`), and saves screenshots in `test-artifacts/`.

## Deploying to GitHub Pages

1. Push this repository to GitHub (`main` branch).
2. Open **Settings → Pages → Build and deployment → Source** and choose **GitHub Actions**.
3. Push to `main` or trigger **Build, Verify & Deploy xoctave-wasm** from the **Actions** tab.
4. Push a version tag (e.g. `git tag v1.0.0 && git push --tags`) to publish `xoctave-wasm-assets.tar.gz`, `runtime-assets.json`, `octave-lock.json`, and `SHA256SUMS` to GitHub Releases.

## License

GNU Octave and distributions containing compiled GNU Octave WebAssembly binaries are licensed under the **GNU General Public License v3.0 or later (GPL-3.0-or-later)**. See `LICENSE` and `NOTICE` for attribution and dependency provenance.
