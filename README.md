# xoctave-wasm

GNU Octave compiled to WebAssembly (`emscripten-wasm32`), packaged with [emscripten-forge](https://www.google.com/search?q=https://prefix.dev/channels/emscripten-forge-6x), [xeus-octave](https://github.com/jupyter-xeus/xeus-octave), and [JupyterLite](https://jupyterlite.readthedocs.io/).

[Demo](https://www.google.com/search?q=https://lyrelabs-app.github.io/xoctave-wasm/) | [Releases](https://www.google.com/search?q=https://github.com/lyrelabs-app/xoctave-wasm/releases)

## Contents

* `scripts/build.sh` installs `xeus-octave` and its `emscripten-wasm32` dependencies with `micromamba`, runs `jupyter lite build` into `dist-pages/app/`, and packages standalone assets into `dist-wasm/`.
* `scripts/pack-assets.py` collects the `empack` runtime files, `octave-cli` binaries when present, `package/octave-lock.json`, and `runtime-assets.json` with SHA-256 digests and byte lengths.
* `scripts/verify-node.mjs` executes `octave-cli` under Node.js 22 against linear algebra, eigenvalue, `ode45`, `fft`, and multi-file `.m` checks.
* `scripts/serve.py` serves `dist-pages/` locally with `application/wasm` MIME types and `Cross-Origin-Opener-Policy` / `Cross-Origin-Embedder-Policy` headers.
* `web/` provides the static landing page (`index.html`, `app.js`, `styles.css`) linking to the notebooks, JupyterLab, and the `xoctave` REPL (`./app/repl/index.html?kernel=xoctave&toolbar=1`).
* `content/` contains four `.ipynb` notebooks (`01_linear_algebra.ipynb`, `02_ode45_mass_spring.ipynb`, `03_fft_spectrum.ipynb`, `04_closed_loop_pid.ipynb`) and `pid_step.m`.
* `build/Dockerfile` builds `dist-pages/` and `dist-wasm/` inside `mambaorg/micromamba:2.10.0-debian12-slim`.
* `tests/test_pack_assets.py` tests manifest generation and bind-mount directory cleanup.
* `tests/browser-smoke.mjs` serves `dist-pages/` and runs Playwright Chromium against the landing page, the REPL route, and `01_linear_algebra.ipynb`.

## Prebuilt Assets

Tagged releases attach `xoctave-wasm-assets.tar.gz`, `SHA256SUMS`, `runtime-assets.json`, and `octave-lock.json`.

```bash
mkdir -p xoctave-wasm-assets
curl -fsSLO https://github.com/lyrelabs-app/xoctave-wasm/releases/latest/download/xoctave-wasm-assets.tar.gz
curl -fsSLO https://github.com/lyrelabs-app/xoctave-wasm/releases/latest/download/SHA256SUMS
sha256sum -c SHA256SUMS
tar -xzf xoctave-wasm-assets.tar.gz -C xoctave-wasm-assets

```

Extracted layout:

```text
xoctave-wasm-assets/
├── runtime-assets.json
└── package/
    ├── octave-lock.json
    ├── cli/
    └── ...

```

`runtime-assets.json` records the bundle version, Octave version, `xeus-octave` version, channel URL, total byte size, and per-file byte counts and SHA-256 hashes. `package/octave-lock.json` records the installed `conda-meta` package versions, build strings, source URLs, licenses, and checksums.

## Building

### Docker

```bash
make build-docker
make serve

```

Open `[http://127.0.0.1:8184](http://127.0.0.1:8184)`.

### Local (Linux / macOS)

Requires `bash`, `curl`, `tar`, and `python3`. If `micromamba` is absent from `PATH`, `scripts/build.sh` downloads a local copy into `build-work/bin/`.

```bash
make build
make serve

```

### Build Variables

| Variable | Default | Description |
| --- | --- | --- |
| `OCTAVE_CHANNEL` | `[https://prefix.dev/emscripten-forge/6x](https://prefix.dev/emscripten-forge/6x)` | Conda channel supplying `emscripten-wasm32` packages |
| `EXTRA_PACKAGES` | *(empty)* | Space-separated extra packages added to the `xeus-octave` environment |
| `PORT` | `8184` | Local HTTP port used by `make serve` |

Example with extra packages:

```bash
EXTRA_PACKAGES="octave-image" make build

```

## Testing

Requires Node.js >= 22 and Python 3.

```bash
make test
make test-node

```

Browser verification with Playwright Chromium:

```bash
npm install
npx playwright install --with-deps chromium
make test-browser

```

`tests/browser-smoke.mjs` starts `scripts/serve.py` on port `8189` (override with `SMOKE_PORT`), checks that `runtime-assets.json` loads on `/`, checks that `/app/repl/index.html?kernel=xoctave&toolbar=1` renders `.jp-CodeConsole`, runs `01_linear_algebra.ipynb`, verifies `Solution x = [4.910714, 4.642857, 3.660714]` and `OCTAVE_SMOKE_OK` in cell output, and writes screenshots to `test-artifacts/`.

## GitHub Actions and Pages

`.github/workflows/build-and-deploy.yml` runs on pushes to `main`, `v*` tags, and manual `workflow_dispatch`.

1. Enable **Settings -> Pages -> Build and deployment -> Source: GitHub Actions**.
2. Push to `main` to build, run `test_pack_assets.py`, `verify-node.mjs`, and `browser-smoke.mjs`, and deploy `dist-pages/` to GitHub Pages.
3. Push a version tag to create a GitHub Release with `xoctave-wasm-assets.tar.gz`, `SHA256SUMS`, `runtime-assets.json`, and `octave-lock.json`:

```bash
git tag v1.0.0
git push --tags

```

## License

GNU Octave and distributions containing compiled GNU Octave WebAssembly binaries are licensed under the GNU General Public License v3.0 or later (`GPL-3.0-or-later`). See `LICENSE` and `NOTICE`.
