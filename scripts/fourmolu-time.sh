#!/usr/bin/env bash
# Time Fourmolu on one package the way its users run it, one process over
# all the package's .hs files: fourmolu-time.sh PKG
#
# Formats a fresh padded copy with `fourmolu --mode inplace FILE...` and
# writes $VERSUS/fourmolu/timing/PKG.json with the exit code, the wall and
# CPU seconds, and the files whose output differs from the one-process-per-
# file run's, which should be none.
here=$(cd "$(dirname "$0")" && pwd)
P=$1
source "$here/env.sh"
LIMIT=${LIMIT:-2400}
F=$VERSUS/fourmolu
O=$VERSUS/orig/$P W=$F/timing-work/$P R=$F/timing/$P.json
[ -e "$R" ] && exit 0
mkdir -p "$F/timing-work" "$F/timing"
rm -rf "$W"
cp -a "$O" "$W"
rm -f "$W/cabal.project"
cd "$W" || exit 1
while IFS= read -r f; do printf '\n\n' >> "$f"; done \
  < <(find . -name '*.hs' -type f)
mapfile -t files < <(sed 's#^#./#' "$VERSUS/attempted/$P.txt")
code=0
if [ ${#files[@]} -gt 0 ]; then
  /run/current-system/sw/bin/time -f '%e %U %S' -o "$W.time" \
    timeout "$LIMIT" "$VERSUS/bin/fourmolu" --mode inplace "${files[@]}" \
    > /dev/null 2> "$W.err"
  code=$?
else
  echo '0 0 0' > "$W.time"
fi
read -r wall user sys < <(grep -E '^[0-9.]+ [0-9.]+ [0-9.]+$' "$W.time")
differ=()
for f in "${files[@]}"; do
  if [ "$(tail -c 2 "$f" | od -An -c | tr -d ' ')" = '\n\n' ]; then
    cmp -s "$O/$f" "$F/work/$P/$f" || differ+=("${f#./}")
  else
    cmp -s "$f" "$F/work/$P/$f" || differ+=("${f#./}")
  fi
done
{
  printf '{"pkg": "%s", "code": %d, "files": %d, "wall": %s, "user": %s, ' \
    "$P" $code ${#files[@]} "$wall" "$user"
  printf '"sys": %s, "differ": [' "$sys"
  sep=
  for f in "${differ[@]}"; do printf '%s"%s"' "$sep" "$f"; sep=', '; done
  printf ']}\n'
} > "$R"
rm -rf "$W" "$W.time" "$W.err"
