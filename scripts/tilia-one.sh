#!/usr/bin/env bash
# Format one package with Tilia: tilia-one.sh PKG
#
# Copy the package, pad every .hs file with two empty lines, run
# `tilia inplace --check-ast --check-idempotence all`, put back what Tilia
# did not write, and run `tilia check --check-ast --check-idempotence all`
# over the result. Tilia ends what it writes with exactly one newline, so
# the files that lost the padding are the ones it wrote.
#
# Writes $VERSUS/tilia/results/PKG.json, logs/PKG.{inplace,check} and
# written/PKG.txt, the files Tilia wrote.
here=$(cd "$(dirname "$0")" && pwd)
P=$1
source "$here/env.sh"
LIMIT=${LIMIT:-2400}
T=$VERSUS/tilia
O=$VERSUS/orig/$P W=$T/work/$P L=$T/logs/$P R=$T/results/$P.json
[ -e "$R" ] && exit 0
mkdir -p "$T/work" "$T/logs" "$T/results" "$T/written"
rm -rf "$W"
cp -a "$O" "$W"
rm -f "$W/cabal.project"
cd "$W" || exit 1
mapfile -d '' files < <(find . -name '*.hs' -type f -print0 | sort -z)
for f in "${files[@]}"; do printf '\n\n' >> "$f"; done
timed() {
  local out=$1
  shift
  /run/current-system/sw/bin/time -f '%e %U %S' -o "$L.time" -a \
    timeout "$LIMIT" "$@" > "$out" 2>&1
}
rm -f "$L.time"
plan=allow-newer
printf 'packages: .\nallow-newer: all\n' > cabal.project
timed "$L.inplace" "$VERSUS/bin/tilia" inplace --check-ast \
  --check-idempotence all
code=$?
if [ $code -eq 3 ]; then
  plan=plain
  printf 'packages: .\n' > cabal.project
  timed "$L.inplace" "$VERSUS/bin/tilia" inplace --check-ast \
    --check-idempotence all
  code=$?
  [ $code -eq 3 ] && plan=none
fi
: > "$T/written/$P.txt"
for f in "${files[@]}"; do
  if [ "$(tail -c 2 "$f" | od -An -c | tr -d ' ')" = '\n\n' ]; then
    cp "$O/$f" "$f"
  else
    printf '%s\n' "${f#./}" >> "$T/written/$P.txt"
  fi
done
ccode=-1
if [ "$plan" != none ]; then
  /run/current-system/sw/bin/time -f '%e %U %S' -o "$L.ctime" \
    timeout "$LIMIT" "$VERSUS/bin/tilia" check --check-ast \
    --check-idempotence all > "$L.check" 2>&1
  ccode=$?
fi
printf '{"pkg": "%s", "plan": "%s", "inplace": %d, "check": %d, "files": %d}\n' \
  "$P" "$plan" $code $ccode ${#files[@]} > "$R"
