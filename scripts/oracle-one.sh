#!/usr/bin/env bash
# Judge the modules one formatter wrote in one package with the oracle:
# oracle-one.sh TOOL PKG, TOOL being tilia or fourmolu.
# Writes $VERSUS/oracle/TOOL/PKG.jsonl, one verdict per module written.
TOOL=$1 P=$2
: "${VERSUS:?VERSUS must name the work directory}"
D=$VERSUS/oracle/$TOOL
R=$D/$P.jsonl
[ -e "$R" ] && exit 0
mkdir -p "$D/jobs"
O=$VERSUS/orig/$P W=$VERSUS/$TOOL/work/$P
case $TOOL in
  tilia) written=$(cat "$VERSUS/tilia/written/$P.txt") ;;
  fourmolu) written=$(awk -F'\t' '$4 == 1 { print $1 }' \
    "$VERSUS/fourmolu/results/$P.tsv") ;;
esac
: > "$D/jobs/$P"
while IFS= read -r f; do
  [ -n "$f" ] && grep -qxF "$f" "$VERSUS/attempted/$P.txt" &&
    printf '%s\t%s\t%s\t%s\n' "$O" "$f" "$O/$f" "$W/$f" >> "$D/jobs/$P"
done <<< "$written"
"$VERSUS/bin/oracle" "$D/jobs/$P" +RTS -M4g -RTS > "$R.tmp" 2> "$D/$P.err"
mv "$R.tmp" "$R"
