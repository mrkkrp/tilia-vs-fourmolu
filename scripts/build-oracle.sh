#!/usr/bin/env bash
# Build the oracle and tilia-targets with the system's GHC and Cabal, in
# the Cabal directory Fourmolu was built in, and copy them to $VERSUS/bin.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
: "${VERSUS:?VERSUS must name the work directory}"
export BARE_CABAL_DIR=$VERSUS/cabal-build
"$here/bare.sh" "$here/../oracle" cabal build exe:oracle exe:tilia-targets
for exe in oracle tilia-targets; do
  cp "$("$here/bare.sh" "$here/../oracle" cabal list-bin "exe:$exe")" \
    "$VERSUS/bin/$exe"
done
