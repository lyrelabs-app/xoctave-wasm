# xoctave-wasm

Run GNU Octave in a JupyterLite notebook or console. The browser kernel uses [xeus-octave](https://github.com/jupyter-xeus/xeus-octave) and packages from [emscripten-forge](https://prefix.dev/channels/emscripten-forge-6x).

[Open the examples](https://lyrelabs-app.github.io/xoctave-wasm/) · [Download a release](https://github.com/lyrelabs-app/xoctave-wasm/releases)

## Build profiles

Release archives include the current full build and the 11.3 channel build. The two kernels can have the same Octave version and different numerical libraries.

Use `npm run build` to compile the numerical libraries from source. Use `npm run build:channel` for a prebuilt kernel. The libraries available in the channel depend on the selected release. For example, the 11.3.0 channel package provides ARPACK and FFTW but lacks UMFPACK. For that package, use `eigs(L, 1, 'sa')` to find the smallest eigenvalue of a real symmetric matrix without shift-invert factorization.

`npm run build:matrix` adds the selected kernels to `dist-wasm/package/catalog.json`. Each additional kernel has its own manifest and checksums. A version request requires matching packages in the selected channel. The legacy 7.2 entry contains metadata only.

## Download Assets

```bash
# Download to default location (./public/core/xoctave)
npx xoctave-wasm download-assets

# Or specify custom destination
npx xoctave-wasm download-assets ./static/wasm
```

## Usage (Runner API)

```js
import { OctaveRunner, XOctave } from 'xoctave-wasm';

// Default engineMode ('xoctave') selects the current feature-complete xoctave build
const runner = new OctaveRunner({ basePath: './wasm' });
await runner.initialize(true);

const octave = new XOctave(runner);
iframe.src = octave.notebookUrl('01_linear_algebra.ipynb');
// Or live REPL:
// iframe.src = octave.replUrl();
```

## Building from Source

```bash
# Default backward-compatible full build (Docker or local)
make build-docker   # or: make build
make test
make test-node

# Optional multi-version matrix build (keeps current xoctave as default)
make build-matrix

# Run the GitHub Pages example locally
npm run pages-example
# Open http://127.0.0.1:8184
```

## Browser Verification

```bash
npm install
npx playwright install --with-deps chromium
make test-browser
```

## License

GNU Octave and distributions containing compiled GNU Octave WebAssembly binaries are licensed under the **GNU General Public License v3.0 or later (GPL-3.0-or-later)**. See `LICENSE` and `NOTICE` for copyright notices and dependency licences.
