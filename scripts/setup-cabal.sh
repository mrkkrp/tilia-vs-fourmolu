#!/usr/bin/env bash
# Make a Cabal directory for the run: setup-cabal.sh DIR [FROM]
# With FROM, copy that Cabal directory (index and downloaded tarballs) and
# point its config at DIR; without it, fetch the Hackage index at the
# index state in index-state.txt.
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
dir=$1
from=${2:-}
mkdir -p "$dir"
if [ -n "$from" ]; then
  cp -a "$from/." "$dir/"
  sed -i "s#$from#$dir#g" "$dir/config"
else
  cat > "$dir/config" <<EOF
repository hackage.haskell.org
  url: http://hackage.haskell.org/
remote-repo-cache: $dir/packages
build-summary: $dir/logs/build.log
remote-build-reporting: none
jobs: \$ncpus
installdir: $dir/bin
EOF
  CABAL_DIR=$dir cabal update "hackage.haskell.org,$(cat "$here/index-state.txt")"
fi
