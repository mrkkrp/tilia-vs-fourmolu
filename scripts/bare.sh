#!/usr/bin/env bash
# Run a command in the bare environment: bare.sh DIR CMD ARGS...
# VERSUS names the work directory; BARE_CACHE, BARE_CABAL_DIR and BARE_PATH
# override the cache, the Cabal directory and PATH.
here=$(cd "$(dirname "$0")" && pwd)
exec env -i HOME="$HOME" VERSUS="$VERSUS" BARE_CACHE="$BARE_CACHE" \
  BARE_CABAL_DIR="$BARE_CABAL_DIR" BARE_PATH="$BARE_PATH" \
  "$BASH" -c '
for v in BARE_CACHE BARE_CABAL_DIR BARE_PATH; do
  [ -z "${!v}" ] && unset "$v"
done
source "$1/env.sh"
shift
cd "$1" && shift && exec "$@"' bare "$here" "$@"
