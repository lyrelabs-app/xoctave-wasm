#!/usr/bin/env bash
set -euo pipefail

export CFLAGS="${CFLAGS:-} -fPIC"
for precision in double single; do
  flags=()
  if [[ "$precision" == single ]]; then
    flags+=(--enable-single)
  fi
  mkdir -p "build-$precision"
  (
    cd "build-$precision"
    emconfigure ../configure \
      --prefix="$PREFIX" --host="$HOST" --build="$BUILD" \
      --enable-static --disable-shared --enable-pic \
      --disable-fortran --disable-threads --disable-openmp --disable-mpi \
      --disable-doc "${flags[@]}"
    emmake make -j"${CPU_COUNT:-2}"
    emmake make install
  )
done
