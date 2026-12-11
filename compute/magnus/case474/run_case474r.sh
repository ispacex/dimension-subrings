#!/bin/bash
# MATH-474 (wiki 891 Sec. 24): s = 3, chains of depth exactly 5 (for every k >= 6) by the pair family reduced by
# legal base changes (orbp474.py, Lemma 24.3).  Together with Theorem 24.4 (depth <= 4) this covers depth <= 5,
# in particular all chains at k = 6 (gamma_4 = C_729).
# Usage: run_case474r.sh [PAR] [NP]
#  1. count 4, 5 (information).
#  2. selftest: vectorized HNF and move permutations vs diag467.hnf_key.
#  3. ocmp 3, 4: full connected components over all pairs vs morb representatives on 4 (type, A) at
#     j0 = C (C = 3), j0 = 2 (C = 3) and j0 = 3 (C = 4, 4 530 816 pairs each) -- MISSED 0.
#  4. morb 4 part 0 of 36: regression against case474q (40 029 checks, FAILING 0).
#  5. morb 5: all 175 admissible cut types (mod 3^6), all A, exact depth 5: FAILING 0.  Controls without (D2), (Kt)
#             on part 0 of NP must fail.
# Durable copy: $JOB_CACHE/m474r/<date>.  Exit 0 iff every claim holds and every required control fails.
set -uo pipefail
PAR=${1:-4}; NP=${2:-72}
cd "$(dirname "$0")"
. ../case467/env467.sh
OUT=${JOB_OUT:-$PWD/out474r}; mkdir -p "$OUT"; st=0
D=${JOB_CACHE:+$JOB_CACHE/m474r/$(date +%Y%m%d-%H%M%S)}; [ -n "$D" ] && mkdir -p "$D"
save() { [ -n "$D" ] && cp "$OUT"/*.txt "$OUT"/*.args "$D"/ 2>/dev/null; true; }
{ python3 orbp474.py count 4 && python3 orbp474.py count 5; } > "$OUT/count.txt" 2>&1; rc_c=$?; cat "$OUT/count.txt"
python3 orbp474.py selftest > "$OUT/selftest.txt" 2>&1; rc_s=$?; cat "$OUT/selftest.txt"
{ echo "ocmp 3 81,81,81 0,1,2"
  echo "ocmp 3 27,81,243 2"
  echo "ocmp 4 81,243,243 0"
  echo "ocmp 4 81,6561,6561 1,2"; } > "$OUT/ocmp.args"
xargs -P "$PAR" -L 1 python3 orbp474.py < "$OUT/ocmp.args" > "$OUT/ocmp.txt" 2>&1; rc0=$?; cat "$OUT/ocmp.txt"; save
{ echo "morb 4 0 36"
  for p in $(seq 0 $((NP - 1))); do echo "morb 5 $p $NP"; done
  echo "morb 5 0 $NP D2"; echo "morb 5 0 $NP Kt"; } > "$OUT/morb.args"
total=$(wc -l < "$OUT/morb.args"); : > "$OUT/morb.txt"; echo "0/$total" > "${JOB_ROOT:-$OUT}/progress"
xargs -P "$PAR" -L 1 bash -c 'set -o pipefail; python3 orbp474.py "$@" 2>&1 | tee -a '"$OUT"'/morb.txt; r=$?; echo "$(grep -c "^MORB" '"$OUT"'/morb.txt)/'"$total"'" > '"${JOB_ROOT:-$OUT}"'/progress; exit $r' _ \
   < "$OUT/morb.args"; rc1=$?
no=$(grep -c "^OCMP" "$OUT/ocmp.txt"); mo=$(grep "^OCMP" "$OUT/ocmp.txt" | sed 's/.*MISSED \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
echo "ocmp: $no of 4 lines, MISSED $mo (must be 0)"; [ "$no" -eq 4 ] && [ "$mo" -eq 0 ] || st=1
r4=$(grep "^MORB C 4 part 0 of 36 drop \[\] " "$OUT/morb.txt" | sed 's/.*checks \([0-9]*\).*/\1/'); r4=${r4:-0}
f4=$(grep "^MORB C 4 part 0 of 36 drop \[\] " "$OUT/morb.txt" | sed 's/.*FAILING \([0-9]*\).*/\1/'); f4=${f4:-1}
echo "morb 4 regression: part 0 checks $r4 (must be 40029), FAILING $f4"; [ "$r4" -eq 40029 ] && [ "$f4" -eq 0 ] || st=1
n=$(grep -c "^MORB C 5 part .* drop \[\] " "$OUT/morb.txt")
r=$(grep "^MORB C 5 part .* drop \[\] " "$OUT/morb.txt" | sed 's/.*checks \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
f=$(grep "^MORB C 5 part .* drop \[\] " "$OUT/morb.txt" | sed 's/.*FAILING \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
echo "morb 5: parts $n of $NP, checks $r, FAILING $f"; [ "$n" -eq "$NP" ] && [ "$r" -gt 0 ] && [ "$f" -eq 0 ] || st=1
for X in D2 Kt; do
  x=$(grep "^MORB C 5 .*'$X'" "$OUT/morb.txt" | sed 's/.*FAILING \([0-9]*\).*/\1/'); x=${x:-0}
  echo "morb 5 control without $X: failing $x (must be > 0)"; [ "$x" -gt 0 ] || st=1
done
[ "$rc_c" -eq 0 ] && [ "$rc_s" -eq 0 ] && [ "$rc0" -eq 0 ] && [ "$rc1" -eq 0 ] || { echo "rc $rc_c $rc_s $rc0 $rc1"; st=1; }
echo "overall ok=$((1 - st))" | tee "$OUT/overall.txt"
save; [ -n "$D" ] && echo "copied to $D"
exit $st
