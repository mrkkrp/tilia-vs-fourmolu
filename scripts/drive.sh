#!/usr/bin/env bash
# Run a per-package script over every package, JOBS at a time (16 by
# default), in the bare environment: drive.sh SCRIPT [ARG...], each
# package's name going after the arguments.
here=$(cd "$(dirname "$0")" && pwd)
: "${VERSUS:?VERSUS must name the work directory}"
script=$1
shift
log=$VERSUS/drive-$(basename "$script" .sh)${1:+-$1}.log
echo "start $(date +%s) $(date)" >> "$log"
xargs -a "$here/../packages.txt" -P "${JOBS:-16}" -n 1 \
  "$here/bare.sh" / "$here/$script" "$@"
echo "end $(date +%s) $(date)" >> "$log"
