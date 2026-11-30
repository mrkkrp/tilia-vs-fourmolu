# The bare environment both formatters run in: the system's GHC and Cabal
# on PATH and nothing else, and a Cabal directory and caches of the run's
# own. Source it with VERSUS set to the work directory.
: "${VERSUS:?VERSUS must name the work directory}"
export PATH=${BARE_PATH:-/etc/profiles/per-user/mark/bin:/run/current-system/sw/bin}
export CABAL_DIR=${BARE_CABAL_DIR:-$VERSUS/cabal}
export XDG_CACHE_HOME=${BARE_CACHE:-$VERSUS/cache}
export XDG_CONFIG_HOME=$VERSUS/config
export LANG=C.UTF-8
