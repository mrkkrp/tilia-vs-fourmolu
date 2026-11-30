#!/usr/bin/env bash
# Build Fourmolu 0.21.0.0 from Hackage with the system's GHC and Cabal, in
# a Cabal directory of its own with the run's index, and copy the binary to
# $VERSUS/bin/fourmolu.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
: "${VERSUS:?VERSUS must name the work directory}"
build=$VERSUS/cabal-build
if [ ! -e "$build/config" ]; then
  mkdir -p "$build/packages/hackage.haskell.org"
  cp -a "$VERSUS"/cabal/packages/hackage.haskell.org/01-index.* \
    "$build/packages/hackage.haskell.org/"
  sed "s#$VERSUS/cabal#$build#g" "$VERSUS/cabal/config" > "$build/config"
fi
mkdir -p "$VERSUS/bin" "$VERSUS/fourmolu-build"
BARE_CABAL_DIR=$build "$here/bare.sh" "$VERSUS/fourmolu-build" \
  cabal install fourmolu-0.21.0.0 --installdir="$VERSUS/bin" \
  --install-method=copy --overwrite-policy=always
"$VERSUS/bin/fourmolu" --version
