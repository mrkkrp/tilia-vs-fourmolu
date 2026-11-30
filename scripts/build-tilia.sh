#!/usr/bin/env bash
# Build Tilia at the commit compared, in its own development shell, and
# copy the binary to $VERSUS/bin/tilia.
set -euo pipefail
: "${VERSUS:?VERSUS must name the work directory}"
commit=64a6dc141162fb6238d13c147910f53bbca78428
src=$VERSUS/tilia-src
[ -d "$src" ] || git clone https://github.com/mrkkrp/tilia.git "$src"
git -C "$src" checkout --detach "$commit"
mkdir -p "$VERSUS/bin"
(cd "$src" && nix develop -c cabal build exe:tilia &&
  cp "$(nix develop -c cabal list-bin exe:tilia)" "$VERSUS/bin/tilia")
"$VERSUS/bin/tilia" --version
