#!/bin/bash
# MATH-474 (wiki 891 Sec. 24): information run for conjecture M' (monomial-wise vanishing) at C = 2, 3 on the orbit
# representatives of orbp474 (exact depth C, all admissible types, all A); controls without (D2), (Kt).
# Claims checked: FAILING 0 (R = 0 again); WEAK-MONOMIAL is reported (0 supports M'); controls must show > 0.
set -uo pipefail
PAR=${1:-4}; cd "$(dirname "$0")"; . ../case467/env467.sh
OUT=${JOB_OUT:-$PWD/out474m}; mkdir -p "$OUT"; st=0
{ for p in $(seq 0 6); do echo "mmono 2 $p 7"; done; for p in $(seq 0 11); do echo "mmono 3 $p 12"; done
  echo "mmono 2 0 7 D2"; echo "mmono 2 0 7 Kt"; echo "mmono 3 0 12 D2"; echo "mmono 3 0 12 Kt"; } > "$OUT/mono.args"
xargs -P "$PAR" -L 1 python3 orbp474.py < "$OUT/mono.args" > "$OUT/mono.txt" 2>&1; rc=$?
cat "$OUT/mono.txt"
for C in 2 3; do
  NPC=$([ $C -eq 2 ] && echo 7 || echo 12)
  n=$(grep -c "^MMONO C $C .*drop \[\] " "$OUT/mono.txt")
  c=$(grep "^MMONO C $C .*drop \[\] " "$OUT/mono.txt" | sed 's/.*checks \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
  f=$(grep "^MMONO C $C .*drop \[\] " "$OUT/mono.txt" | sed 's/.*FAILING \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
  w=$(grep "^MMONO C $C .*drop \[\] " "$OUT/mono.txt" | sed 's/.*WEAK-MONOMIAL \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
  echo "mmono $C: parts $n of $NPC, checks $c, FAILING $f, WEAK-MONOMIAL $w (information)"; [ "$n" -eq "$NPC" ] && [ "$f" -eq 0 ] || st=1
  for X in D2 Kt; do
    x=$(grep "^MMONO C $C .*'$X'" "$OUT/mono.txt" | sed 's/.*WEAK-MONOMIAL \([0-9]*\).*/\1/'); x=${x:-0}
    echo "mmono $C control without $X: weak $x (must be > 0)"; [ "$x" -gt 0 ] || st=1
  done
done
[ "$rc" -eq 0 ] || st=1
echo "overall ok=$((1 - st))"
if [ -n "${JOB_CACHE:-}" ]; then D=$JOB_CACHE/m474m/$(date +%Y%m%d-%H%M%S); mkdir -p "$D" && cp "$OUT"/*.txt "$OUT"/*.args "$D"/ && echo "copied to $D"; fi
exit $st
