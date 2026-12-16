# build/Dockerfile
# Reproducible container builder producing dist-pages/ (GitHub Pages demo)
# and dist-wasm/ (SHA-256 verified standalone WASM bundle).
FROM mambaorg/micromamba:2.10.0-debian12-slim

USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
    bash ca-certificates curl git tar gzip bzip2 findutils patch make \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /src
COPY . /src/

ENV WORK_DIR=/tmp/xoctave-work \
    OUT_PAGES=/out/dist-pages \
    OUT_WASM=/out/dist-wasm \
    OCTAVE_CHANNEL=https://prefix.dev/emscripten-forge/6x \
    BUILD_FROM_SOURCE=1 \
    INCLUDE_FORGE_PACKAGES=1

ENTRYPOINT []
CMD ["bash", "/src/scripts/build.sh"]
