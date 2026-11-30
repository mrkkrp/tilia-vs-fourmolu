#!/usr/bin/env bash
# Format one package with Fourmolu, one process per file: fourmolu-one.sh PKG
#
# Copy the package, pad every .hs file with two empty lines as the Tilia
# run does, and run `fourmolu --mode inplace FILE` from the package's root
# on each, with Fourmolu's defaults: its own AST check, the package's
# .cabal file and a fourmolu.yaml of the package's if it has one. Put back
# what Fourmolu did not write, then run `fourmolu --mode check FILE` over
# what it wrote. The package shares one time limit per pass. Each process
# formats one file, so it runs on one core (+RTS -N1), which changes
# nothing but the time it takes.
#
# Writes $VERSUS/fourmolu/results/PKG.tsv, one line per file: the path,
# the exit codes of both passes (-1 where a pass did not run, 124 where it
# ran out of time), whether the file was written, and the wall time of the
# first pass in microseconds. The standard error of each run is kept under
# logs/PKG/N.{inplace,check}, N being the file's line in the TSV.
here=$(cd "$(dirname "$0")" && pwd)
P=$1
source "$here/env.sh"
LIMIT=${LIMIT:-2400}
F=$VERSUS/fourmolu
O=$VERSUS/orig/$P W=$F/work/$P L=$F/logs/$P R=$F/results/$P.tsv
[ -e "$R" ] && exit 0
mkdir -p "$F/work" "$F/results"
rm -rf "$W" "$L"
mkdir -p "$L"
cp -a "$O" "$W"
rm -f "$W/cabal.project"
cd "$W" || exit 1
while IFS= read -r f; do printf '\n\n' >> "$f"; done \
  < <(find . -name '*.hs' -type f)
mapfile -t files < <(sed 's#^#./#' "$VERSUS/attempted/$P.txt")
run() {
  local deadline=$1 err=$2
  shift 2
  local left=$((deadline - $(date +%s)))
  if [ $left -le 0 ]; then
    echo "out of time" > "$err"
    return 124
  fi
  timeout "$left" "$VERSUS/bin/fourmolu" "$@" +RTS -N1 -RTS 2> "$err" > /dev/null
}
codes=() secs=()
deadline=$(( $(date +%s) + LIMIT ))
for i in "${!files[@]}"; do
  t0=${EPOCHREALTIME/./}
  run $deadline "$L/$i.inplace" --mode inplace "${files[$i]}"
  codes[$i]=$?
  secs[$i]=$(( ${EPOCHREALTIME/./} - t0 ))
done
written=()
for i in "${!files[@]}"; do
  f=${files[$i]}
  if [ "$(tail -c 2 "$f" | od -An -c | tr -d ' ')" = '\n\n' ]; then
    cp "$O/$f" "$f"
    written[$i]=0
  else
    written[$i]=1
  fi
done
checks=()
deadline=$(( $(date +%s) + LIMIT ))
for i in "${!files[@]}"; do
  if [ "${written[$i]}" = 1 ]; then
    run $deadline "$L/$i.check" --mode check "${files[$i]}"
    checks[$i]=$?
  else
    checks[$i]=-1
  fi
done
for i in "${!files[@]}"; do
  printf '%s\t%d\t%d\t%d\t%s\n' "${files[$i]#./}" "${codes[$i]}" \
    "${checks[$i]}" "${written[$i]}" "${secs[$i]}"
done > "$R.tmp"
mv "$R.tmp" "$R"
