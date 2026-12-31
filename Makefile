SHELL := /bin/bash
OCTAVE_CHANNEL ?= https://prefix.dev/emscripten-forge/6x
BUILD_FROM_SOURCE ?= 1
INCLUDE_FORGE_PACKAGES ?= 1
EXTRA_PACKAGES ?=
BUILD_PROFILES ?= xoctave:current:full
WASM_BUNDLE_REV ?= 2
PORT ?= 8184

.PHONY: help build build-channel build-matrix build-docker serve pages-example download-assets test test-node test-browser clean

help:
	@echo "Targets:"
	@echo "  make build            Compile default feature-complete GNU Octave + xeus-octave WASM + Pages site"
	@echo "  make build-channel    Assemble quickly from prebuilt emscripten-forge/6x packages"
	@echo "  make build-matrix     Build multiple Octave WASM profiles (BUILD_PROFILES) keeping xoctave as default"
	@echo "  make build-docker     Build inside Docker"
	@echo "  make download-assets  Download latest prebuilt xoctave-wasm release assets"
	@echo "  make serve            Serve dist-pages/ at http://127.0.0.1:$(PORT)"
	@echo "  make pages-example    Run TeXlyre-style example/github-pages-example server"
	@echo "  make test             Run Python unit tests"
	@echo "  make test-node        Run Node.js WASM numerical & C++ library smoke tests"
	@echo "  make test-browser     Run headless Playwright Chromium verification against dist-pages/"
	@echo "  make clean            Remove build outputs"

build:
	OCTAVE_CHANNEL="$(OCTAVE_CHANNEL)" BUILD_FROM_SOURCE="$(BUILD_FROM_SOURCE)" INCLUDE_FORGE_PACKAGES="$(INCLUDE_FORGE_PACKAGES)" EXTRA_PACKAGES="$(EXTRA_PACKAGES)" WASM_BUNDLE_REV="$(WASM_BUNDLE_REV)" bash scripts/build.sh

build-channel:
	OCTAVE_CHANNEL="$(OCTAVE_CHANNEL)" BUILD_FROM_SOURCE=0 INCLUDE_FORGE_PACKAGES="$(INCLUDE_FORGE_PACKAGES)" EXTRA_PACKAGES="$(EXTRA_PACKAGES)" WASM_BUNDLE_REV="$(WASM_BUNDLE_REV)" bash scripts/build.sh

build-matrix:
	BUILD_PROFILES="$(BUILD_PROFILES)" OCTAVE_CHANNEL="$(OCTAVE_CHANNEL)" BUILD_FROM_SOURCE="$(BUILD_FROM_SOURCE)" INCLUDE_FORGE_PACKAGES="$(INCLUDE_FORGE_PACKAGES)" EXTRA_PACKAGES="$(EXTRA_PACKAGES)" WASM_BUNDLE_REV="$(WASM_BUNDLE_REV)" bash scripts/build-matrix.sh

build-docker:
	mkdir -p dist-pages dist-wasm
	docker build -f build/Dockerfile -t xoctave-wasm-builder .
	docker run --rm \
		-e OCTAVE_CHANNEL="$(OCTAVE_CHANNEL)" \
		-e BUILD_FROM_SOURCE="$(BUILD_FROM_SOURCE)" \
		-e INCLUDE_FORGE_PACKAGES="$(INCLUDE_FORGE_PACKAGES)" \
		-e EXTRA_PACKAGES="$(EXTRA_PACKAGES)" \
		-e WASM_BUNDLE_REV="$(WASM_BUNDLE_REV)" \
		-v "$$(pwd)/dist-pages:/out/dist-pages" \
		-v "$$(pwd)/dist-wasm:/out/dist-wasm" \
		xoctave-wasm-builder

download-assets:
	node scripts/download-assets.mjs

serve:
	@test -f dist-pages/index.html || (echo "dist-pages/index.html not found. Run 'make build-docker' or 'make build' first." >&2; exit 1)
	python3 scripts/serve.py --dir dist-pages --port "$(PORT)"

pages-example: serve

test:
	python3 -m unittest discover -s tests -p "test_*.py" -v

test-node:
	node scripts/verify-node.mjs build-work/envs/xeus-octave

test-browser:
	node tests/browser-smoke.mjs dist-pages test-artifacts

clean:
	rm -rf build-work dist-pages dist-wasm test-artifacts xoctave-wasm-assets.tar.gz SHA256SUMS
