#!/usr/bin/env bash
# Fetch every package with `cabal get` into $VERSUS/orig, which both runs
# copy from and never write to.
set -u
here=$(cd "$(dirname "$0")" && pwd)
: "${VERSUS:?VERSUS must name the work directory}"
mkdir -p "$VERSUS/orig"
xargs -a "$here/../packages.txt" -P "${JOBS:-16}" -I{} \
  "$here/bare.sh" "$VERSUS/orig" sh -c '[ -d "$1" ] || cabal get -v0 "$1"' _ {}
