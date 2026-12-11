#!/bin/bash
# MATH-474 (wiki 891 Sec. 24): s = 3, chains of depth <= 3 for every k -- the pair reduction (pair474.py).
# Usage: run_case474p.sh [PAR] [NP]
#  1. count:  pair474 count 2, 3 (information).
#  2. cross:  pair474 cross on random chains on admissible real types (k, C) = (5,3), (6,3), (7,3), (5,2), (6,2):
#             pair inside the enumerated family, sigma divisible by 3^(k-C-1), verdict(full mod 3^k) == verdict(pair
#             model).  Controls: without (D2) full-model failures occur and coincide (DIFFERENT 0); depth > C chains
#             outside the family occur (the family test can say no).
#  3. mpair:  C = 3, all 60 admissible cut types, all A, all pairs: 84 633 240 configurations, R = 0.
#             Consistency: mpair 2 (1 220 960 configurations, a subfamily of mdeep 3 2) has 0 failures.
#             Controls on part 0 of NP: without (D2) and without (Kt) failures must occur.
# Durable copy: $JOB_CACHE/m474p/<date>.  Exit 0 iff every claim holds and every required control fails.
set -uo pipefail
PAR=${1:-4}; NP=${2:-48}
cd "$(dirname "$0")"
. ../case467/env467.sh
OUT=${JOB_OUT:-$PWD/out474p}; mkdir -p "$OUT"; st=0
D=${JOB_CACHE:+$JOB_CACHE/m474p/$(date +%Y%m%d-%H%M%S)}; [ -n "$D" ] && mkdir -p "$D"
save() { [ -n "$D" ] && cp "$OUT"/*.txt "$OUT"/*.args "$D"/ 2>/dev/null; true; }
{ python3 pair474.py count 2; python3 pair474.py count 3; } > "$OUT/count.txt" 2>&1; cat "$OUT/count.txt"
{ echo "cross 5 3 3000 1"; echo "cross 6 3 2000 2"; echo "cross 7 3 1000 3"; echo "cross 5 2 3000 4"; echo "cross 6 2 2000 5"
  echo "cross 5 3 3000 1 D2"; echo "cross 6 2 2000 5 D2"; } > "$OUT/cross.args"
xargs -P "$PAR" -L 1 python3 pair474.py < "$OUT/cross.args" > "$OUT/cross.txt" 2>&1; rc1=$?
cat "$OUT/cross.txt"; save
{ echo "mpair 3 0 $NP D2"; echo "mpair 3 0 $NP Kt"; for p in $(seq 0 $((NP - 1))); do echo "mpair 3 $p $NP"; done
  for p in 0 1 2 3; do echo "mpair 2 $p 4"; done; } > "$OUT/mpair.args"
total=$(wc -l < "$OUT/mpair.args"); : > "$OUT/mpair.txt"; echo "0/$total" > "${JOB_ROOT:-$OUT}/progress"
xargs -P "$PAR" -L 1 sh -c 'python3 pair474.py "$@"; r=$?; echo "$(grep -c "^MPAIR" '"$OUT"'/mpair.txt)/'"$total"'" > '"${JOB_ROOT:-$OUT}"'/progress; exit $r' _ \
   < "$OUT/mpair.args" >> "$OUT/mpair.txt" 2>&1; rc2=$?
cat "$OUT/mpair.txt"
# claims
cl=$(grep -c "^PCROSS.*drop \[\] " "$OUT/cross.txt")
bad=$(grep "^PCROSS.*drop \[\] " "$OUT/cross.txt" | sed 's/.*OUTSIDE-FAMILY \([0-9]*\) .*sigma-not-divisible \([0-9]*\) DIFFERENT \([0-9]*\).*/\1 \2 \3/' | awk '{s+=$1+$2+$3} END{print s+0}')
ctl=$(grep "^PCROSS.*drop \[\] " "$OUT/cross.txt" | sed 's/.*outside family \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
cmp=$(grep "^PCROSS.*drop \[\] " "$OUT/cross.txt" | grep -o "\[[0-9]*, [0-9]*, [0-9]*, [0-9]*\]" | awk -F'[][, ]+' '{s+=$3} END{print s+0}')
echo "cross: $cl of 5 lines, compared $cmp, OUTSIDE+nondivisible+DIFFERENT $bad (must be 0); depth>C outside family $ctl (must be > 0)"
[ "$cl" -eq 5 ] && [ "$bad" -eq 0 ] && [ "$ctl" -gt 0 ] || st=1
ff=$(grep "^PCROSS.*'D2'" "$OUT/cross.txt" | grep -o "\[[0-9]*, [0-9]*, [0-9]*, [0-9]*\]" | awk -F'[][, ]+' '{s+=$4} END{print s+0}')
fd=$(grep "^PCROSS.*'D2'" "$OUT/cross.txt" | awk '{s+=$NF} END{print s+0}')
echo "cross control without D2: full failing $ff (must be > 0), DIFFERENT $fd (must be 0)"; [ "$ff" -gt 0 ] && [ "$fd" -eq 0 ] || st=1
nm=$(grep -c "^MPAIR C 3 part .* drop \[\] " "$OUT/mpair.txt")
cm=$(grep "^MPAIR C 3 part .* drop \[\] " "$OUT/mpair.txt" | sed 's/.*configs \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
fm=$(grep "^MPAIR C 3 part .* drop \[\] " "$OUT/mpair.txt" | sed 's/.*FAILING \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
echo "mpair 3: parts $nm of $NP, configs $cm (must be 84633240), FAILING $fm"
[ "$nm" -eq "$NP" ] && [ "$cm" -eq 84633240 ] && [ "$fm" -eq 0 ] || st=1
c2=$(grep "^MPAIR C 2 part .* drop \[\] " "$OUT/mpair.txt" | sed 's/.*configs \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
f2=$(grep "^MPAIR C 2 part .* drop \[\] " "$OUT/mpair.txt" | sed 's/.*FAILING \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
echo "mpair 2: configs $c2 (must be 1220960), FAILING $f2"; [ "$c2" -eq 1220960 ] && [ "$f2" -eq 0 ] || st=1
for X in D2 Kt; do
  x=$(grep "^MPAIR C 3 .*'$X'" "$OUT/mpair.txt" | sed 's/.*FAILING \([0-9]*\).*/\1/'); x=${x:-0}
  echo "mpair control without $X: failing $x (must be > 0)"; [ "$x" -gt 0 ] || st=1
done
[ "$rc1" -eq 0 ] && [ "$rc2" -eq 0 ] || { echo "xargs rc $rc1 $rc2"; st=1; }
echo "overall ok=$((1 - st))" | tee "$OUT/overall.txt"
save; [ -n "$D" ] && echo "copied to $D"
exit $st
