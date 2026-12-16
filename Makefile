SHELL := /bin/bash
OCTAVE_CHANNEL ?= https://prefix.dev/emscripten-forge/6x
EXTRA_PACKAGES ?=
PORT ?= 8184

.PHONY: help build build-docker serve test test-node test-browser clean

help:
	@echo "Targets:"
	@echo "  make build         Build GNU Octave WASM + GitHub Pages site + dist-wasm/ locally"
	@echo "  make build-docker  Build inside Docker (no local micromamba needed)"
	@echo "  make serve         Serve dist-pages/ at http://127.0.0.1:$(PORT)"
	@echo "  make test          Run asset exporter unit tests"
	@echo "  make test-node     Run live GNU Octave WASM numerical smoke tests in Node.js"
	@echo "  make test-browser  Run headless Playwright Chromium verification against dist-pages/"
	@echo "  make clean         Remove build artifacts"

build:
	OCTAVE_CHANNEL="$(OCTAVE_CHANNEL)" EXTRA_PACKAGES="$(EXTRA_PACKAGES)" bash scripts/build.sh

build-docker:
	mkdir -p dist-pages dist-wasm
	docker build -f build/Dockerfile -t xoctave-wasm-builder .
	docker run --rm \
		-e OCTAVE_CHANNEL="$(OCTAVE_CHANNEL)" \
		-e EXTRA_PACKAGES="$(EXTRA_PACKAGES)" \
		-v "$$(pwd)/dist-pages:/out/dist-pages" \
		-v "$$(pwd)/dist-wasm:/out/dist-wasm" \
		xoctave-wasm-builder

serve:
	@test -f dist-pages/index.html || (echo "dist-pages/index.html not found. Run 'make build-docker' or 'make build' first." >&2; exit 1)
	python3 scripts/serve.py --dir dist-pages --port "$(PORT)"

test:
	python3 -m unittest discover -s tests -p "test_*.py" -v

test-node:
	node scripts/verify-node.mjs build-work/envs/xeus-octave

test-browser:
	node tests/browser-smoke.mjs dist-pages test-artifacts

clean:
	rm -rf build-work dist-pages dist-wasm test-artifacts xoctave-wasm-assets.tar.gz SHA256SUMS
