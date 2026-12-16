# xoctave-wasm

Run GNU Octave in the browser using WebAssembly, built with [emscripten-forge](https://prefix.dev/channels/emscripten-forge-6x), [xeus-octave](https://github.com/jupyter-xeus/xeus-octave), and [JupyterLite](https://jupyterlite.readthedocs.io/).

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

[Live Demo](https://lyrelabs-app.github.io/xoctave-wasm/) | [Releases & Prebuilt WASM Assets](https://github.com/lyrelabs-app/xoctave-wasm/releases)

## Features

- **Full C++ and Fortran Numerical Stack**: Compiles GNU Octave (`liboctave` and `liboctinterp`) with OpenBLAS, LAPACK, FFTW3 (`fftw` double and single precision), SuiteSparse, ARPACK, Qrupdate, GLPK, Qhull, HDF5, SUNDIALS IDA, PCRE2, and dynamic `.oct` module loading
- **Octave Forge Packages**: Discovers and bundles compiled `octave-*` C++ Forge packages from `emscripten-forge/6x` alongside core libraries
- **Client-Side Execution**: Runs inside browser Web Workers and deploys as static files on GitHub Pages, Cloudflare Pages, S3, or any static HTTP server
- **Interactive Notebooks & Live REPL**: Ships with runnable linear algebra, `ode45`/`ode15s`, `fft`, C++ library diagnostics, multi-file `.m` workspace examples, and an embedded `xoctave` REPL console
- **Standalone Asset Bundle**: Exports `xoctave-wasm-assets.tar.gz`, `runtime-assets.json` (SHA-256 manifest), `package/octave-lock.json`, and `SHA256SUMS` for downstream applications
- **Automated Verification**: CI verifies the compiled runtime in Node.js (`octave-cli`) and headless Chromium (Playwright) before publishing releases or deploying GitHub Pages

## Using Prebuilt Assets

Download the latest WebAssembly bundle from GitHub Releases:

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
    ├── octave-lock.json       # Installed package versions, URLs & licenses
    ├── cli/                   # Node.js octave-cli WASM runner
    └── ...                    # empack-packed xoctave.js, xoctave.wasm, and side modules
```

## Building from Source

### Using Docker

```bash
make build-docker
make serve
# Open http://127.0.0.1:8184
```

### Local Build (Linux / macOS)

Installs `micromamba` into `build-work/` if not present on `PATH`:

```bash
make build
make test
make test-node
make serve
```

By default, `make build` compiles GNU Octave and `xeus-octave` from `emscripten-forge/recipes` with FFTW3, HDF5, GLPK, Qhull, Qrupdate, SUNDIALS, SuiteSparse, ARPACK, and PCRE2 enabled, then installs available `octave-*` Forge packages from `emscripten-forge/6x`. To assemble directly from prebuilt channel binaries without recompiling Octave:

```bash
make build-channel
```

### Adding Extra Octave Packages

Pass additional `emscripten-forge` packages via `EXTRA_PACKAGES` or the GitHub Actions workflow dispatch input:

```bash
EXTRA_PACKAGES="octave-image" make build
```

## Browser Verification

Run the headless Playwright Chromium check executed by GitHub Actions:

```bash
npm install
npx playwright install --with-deps chromium
make test-browser
```

This starts `scripts/serve.py`, loads the landing page, verifies `runtime-assets.json`, verifies the live `xoctave` REPL route, executes `01_linear_algebra.ipynb` and `03_fft_spectrum.ipynb` inside Chromium, checks numerical outputs, and saves screenshots in `test-artifacts/`.

## Deploying to GitHub Pages

1. Push this repository to GitHub (`main` branch).
2. Open **Settings → Pages → Build and deployment → Source** and choose **GitHub Actions**.
3. Push to `main` or trigger **Build, Verify & Deploy xoctave-wasm** from the **Actions** tab.
4. Push a version tag (e.g. `git tag v0.1.0 && git push --tags`) to publish `xoctave-wasm-assets.tar.gz`, `runtime-assets.json`, `octave-lock.json`, and `SHA256SUMS` to GitHub Releases.

## License

GNU Octave and distributions containing compiled GNU Octave WebAssembly binaries are licensed under the **GNU General Public License v3.0 or later (GPL-3.0-or-later)**. See `LICENSE` and `NOTICE` for attribution and dependency provenance.
