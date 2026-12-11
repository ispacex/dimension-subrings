#!/bin/bash
# MATH-474 (wiki 891 Sec. 24): s = 3, chains of depth exactly 4 (and, as a cross-check, 3) for every k, by the pair
# family reduced by legal base changes (orbp474.py, Lemma 24.3).
# Usage: run_case474q.sh [PAR] [NP]
#  1. count 3, 4 (information; for C = 3 the lattice count is compared with pair474).
#  2. ocmp:  C = 3 on 6 (type, A): pair orbits by full union-find vs representatives; MISSED must be 0.
#  3. morb 3: all admissible types, all A, exact depth 3 -- must give FAILING 0 (cross-check of the brute force
#             pair474 mpair 3); controls without (D2), (Kt) on part 0 of 12 must fail.
#  4. morb 4: all 108 admissible cut types (mod 243), all A, exact depth 4: FAILING 0.  Controls without (D2), (Kt)
#             on part 0 of NP must fail.
# Durable copy: $JOB_CACHE/m474q/<date>.  Exit 0 iff every claim holds and every required control fails.
set -uo pipefail
PAR=${1:-4}; NP=${2:-36}
cd "$(dirname "$0")"
. ../case467/env467.sh
OUT=${JOB_OUT:-$PWD/out474q}; mkdir -p "$OUT"; st=0
D=${JOB_CACHE:+$JOB_CACHE/m474q/$(date +%Y%m%d-%H%M%S)}; [ -n "$D" ] && mkdir -p "$D"
save() { [ -n "$D" ] && cp "$OUT"/*.txt "$OUT"/*.args "$D"/ 2>/dev/null; true; }
{ python3 orbp474.py count 3; python3 orbp474.py count 4; } > "$OUT/count.txt" 2>&1; cat "$OUT/count.txt"
{ echo "ocmp 3 9,729,729 0"; echo "ocmp 3 27,2187,177147 1,2"; echo "ocmp 3 81,6561,6561 x"; echo "ocmp 3 81,81,81 0,1,2"
  echo "ocmp 3 27,81,243 2"; echo "ocmp 3 9,81,6561 0,2"; } | sed 's/ x$/ ""/' > "$OUT/ocmp.args"
xargs -P "$PAR" -L 1 python3 orbp474.py < "$OUT/ocmp.args" > "$OUT/ocmp.txt" 2>&1; rc0=$?; cat "$OUT/ocmp.txt"; save
{ for p in $(seq 0 11); do echo "morb 3 $p 12"; done; echo "morb 3 0 12 D2"; echo "morb 3 0 12 Kt"
  echo "morb 4 0 $NP D2"; echo "morb 4 0 $NP Kt"; for p in $(seq 0 $((NP - 1))); do echo "morb 4 $p $NP"; done; } > "$OUT/morb.args"
total=$(wc -l < "$OUT/morb.args"); : > "$OUT/morb.txt"; echo "0/$total" > "${JOB_ROOT:-$OUT}/progress"
xargs -P "$PAR" -L 1 sh -c 'python3 orbp474.py "$@"; r=$?; echo "$(grep -c "^MORB" '"$OUT"'/morb.txt)/'"$total"'" > '"${JOB_ROOT:-$OUT}"'/progress; exit $r' _ \
   < "$OUT/morb.args" >> "$OUT/morb.txt" 2>&1; rc1=$?
cat "$OUT/morb.txt"
no=$(grep -c "^OCMP" "$OUT/ocmp.txt"); mo=$(grep "^OCMP" "$OUT/ocmp.txt" | awk '{s+=$NF} END{print s+0}')
echo "ocmp: $no of 6 lines, MISSED $mo (must be 0)"; [ "$no" -eq 6 ] && [ "$mo" -eq 0 ] || st=1
for C in 3 4; do
  NPC=$([ $C -eq 3 ] && echo 12 || echo $NP)
  n=$(grep -c "^MORB C $C part .* drop \[\] " "$OUT/morb.txt")
  r=$(grep "^MORB C $C part .* drop \[\] " "$OUT/morb.txt" | sed 's/.*checks \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
  f=$(grep "^MORB C $C part .* drop \[\] " "$OUT/morb.txt" | sed 's/.*FAILING \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
  echo "morb $C: parts $n of $NPC, checks $r, FAILING $f"; [ "$n" -eq "$NPC" ] && [ "$r" -gt 0 ] && [ "$f" -eq 0 ] || st=1
  for X in D2 Kt; do
    x=$(grep "^MORB C $C .*'$X'" "$OUT/morb.txt" | sed 's/.*FAILING \([0-9]*\).*/\1/'); x=${x:-0}
    echo "morb $C control without $X: failing $x (must be > 0)"; [ "$x" -gt 0 ] || st=1
  done
done
[ "$rc0" -eq 0 ] && [ "$rc1" -eq 0 ] || { echo "xargs rc $rc0 $rc1"; st=1; }
echo "overall ok=$((1 - st))" | tee "$OUT/overall.txt"
save; [ -n "$D" ] && echo "copied to $D"
exit $st
