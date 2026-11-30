#!/usr/bin/env bash
# List the modules Tilia's own target resolution gives each package, from
# the trees Tilia ran in, into $VERSUS/targets.tsv.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
: "${VERSUS:?VERSUS must name the work directory}"
sed "s#^#$VERSUS/tilia/work/#" "$here/../packages.txt" |
  xargs -n 50 "$VERSUS/bin/tilia-targets" \
  > "$VERSUS/targets.tsv"
