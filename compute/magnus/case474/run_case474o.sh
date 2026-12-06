#!/bin/bash
# MATH-474 (wiki 891 Sec. 23.10): s = 5, orbits of elementary chains under the legal moves (orb474.py).
# Usage: run_case474o.sh MODE [PAR] [NPARTS]   (MODE: count, check, invar)
#   count:  selftest (orb474 = fin474.count_mode on s = 3, s = 4 t <= 3); independent orbit check of the root catalogue
#           at s = 5 for t = 3, 4, 5 (all finite-type signatures, NPARTS parts; claim MISMATCH 0); number of orbits of
#           every infinite-type pair (information: cost of the check).
#   check:  R = 0 on one chain of every orbit for all 528 infinite-type pairs (NPARTS parts; claim FAILING 0; Lemma 23.5),
#           controls on part 0: without (Kt) and without (D2) must fail somewhere.  The verdict-invariance numbers
#           (NOT-INVARIANT, legal and ILLEGAL moves) are printed for information only: vacuous on the full model, and a
#           truncated model is not a model of a group (wiki 891 Sec. 23.10, review 06.12.2026; d794285 required them).
#   invar:  tdist (open pairs by t: infinite ones only at t = 3, 4, 5, 528 in all), then the control of the orbit
#           reduction that can fail (orb474 invar, NPARTS parts, NCH chains per pair): CHANGED-LEGAL 0 over all 528
#           pairs, and the reversed moves change the invariants somewhere (> 0).
# Durable copy: $JOB_CACHE/m474o/<date>.  Exit 0 iff every claim holds (and, for check, both controls fail).
set -uo pipefail
MODE=${1:-count}; PAR=${2:-3}; NP=${3:-24}
cd "$(dirname "$0")"
. ../case467/env467.sh
OUT=${JOB_OUT:-$PWD/out474o}; mkdir -p "$OUT"; st=0
run() { local t0=$SECONDS il=0; [ "$1" = ILLEGAL ] && { il=1; shift; }
  ILLEGAL=$il python3 orb474.py "$@"; local rc=$?; echo "TIME $((SECONDS - t0)) s rc $rc illegal $il: $*"; return 0; }
export -f run
if [ "$MODE" = count ]; then
  python3 orb474.py selftest > "$OUT/selftest.txt" 2>&1; cat "$OUT/selftest.txt"
  grep -q "^SELFTEST ok" "$OUT/selftest.txt" || { echo "selftest failed"; st=1; }
  { for p in $(seq 0 $((NP - 1))); do echo "count 5 3,4,5 $p $NP"; done
    for p in $(seq 0 $((NP - 1))); do echo "orbits 5 3,4,5 $p $NP"; done; } > "$OUT/count.args"
  xargs -P "$PAR" -L 1 bash -c 'run "$@"' _ < "$OUT/count.args" > "$OUT/count.txt" 2>&1
  grep -v "^  pair" "$OUT/count.txt"
  nc=$(grep -c "^ORBCOUNT" "$OUT/count.txt"); mm=$(grep "^ORBCOUNT" "$OUT/count.txt" | awk '{s+=$NF} END{print s+0}')
  sg=$(grep "^ORBCOUNT" "$OUT/count.txt" | sed 's/.*signatures \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
  no=$(grep "^ORBCOUNT" "$OUT/count.txt" | sed 's/.* orbits \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
  echo "count: $nc of $NP parts, finite signatures $sg (must be 330, Sec. 23.9-23.10), orbits $no, MISMATCH $mm"
  [ "$nc" -eq "$NP" ] && [ "$mm" -eq 0 ] && [ "$sg" -eq 330 ] || st=1
  ni=$(grep -c "^ORBITS" "$OUT/count.txt")
  ip=$(grep "^ORBITS" "$OUT/count.txt" | sed 's/.*infinite (d,A) \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
  io=$(grep "^ORBITS" "$OUT/count.txt" | sed 's/.* orbits \([0-9]*\) sec.*/\1/' | awk '{s+=$1} END{print s+0}')
  ic=$(grep "^ORBITS" "$OUT/count.txt" | sed 's/.* chains \([0-9]*\) orbits.*/\1/' | awk '{s+=$1} END{print s+0}')
  echo "infinite: $ni of $NP parts, pairs $ip (must be 528), chains $ic, orbit representatives to check $io"
  [ "$ni" -eq "$NP" ] && [ "$ip" -eq 528 ] || st=1
elif [ "$MODE" = check ]; then
  { for p in $(seq 0 $((NP - 1))); do echo "check 5 3,4,5 $p $NP"; done
    echo "check 5 3,4,5 0 $NP D2"; echo "check 5 3,4,5 0 $NP Kt"; echo "ILLEGAL check 5 3,4,5 0 $NP D2"; } > "$OUT/check.args"
  xargs -P "$PAR" -L 1 bash -c 'run "$@"' _ < "$OUT/check.args" > "$OUT/check.txt" 2>&1
  grep -v "^  pair" "$OUT/check.txt"
  L=$(grep "^ORBCHECK.*drop \[\] illegal 0 " "$OUT/check.txt")
  nk=$(echo "$L" | grep -c ORBCHECK); ip=$(echo "$L" | sed 's/.*infinite (d,A) \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
  nr=$(echo "$L" | sed 's/.*representatives \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
  fk=$(echo "$L" | sed 's/.*FAILING \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
  iv=$(echo "$L" | sed 's/.*invariance checked \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
  ni=$(echo "$L" | sed 's/.*NOT-INVARIANT \([0-9]*\).*/\1/' | awk '{s+=$1} END{print s+0}')
  echo "check: $nk of $NP parts, pairs $ip (must be 528), representatives $nr, FAILING $fk, invariance checked $iv, NOT-INVARIANT $ni"
  # every orbit has its representative: the sum must be the number of orbits of the 528 pairs (count mode, "orbits 5 3,4,5")
  echo "representatives $nr (must be 7992920, the orbit total of the count job)"
  [ "$nk" -eq "$NP" ] && [ "$ip" -eq 528 ] && [ "$fk" -eq 0 ] && [ "$nr" -eq 7992920 ] || st=1
  f() { grep "^ORBCHECK.*'$1'\] illegal $2 " "$OUT/check.txt" | sed "s/.*$3 \([0-9]*\).*/\1/"; }
  for D in D2 Kt; do
    x=$(f $D 0 FAILING); x=${x:-0}
    echo "control without $D: failing $x (must be > 0)"; [ "$x" -gt 0 ] || st=1
  done
  a=$(f D2 0 "invariance checked"); a=${a:-0}; b=$(f D2 0 NOT-INVARIANT); b=${b:--1}
  echo "information: without D2, legal moves: invariance checked $a, NOT-INVARIANT $b (a truncated model need not be invariant)"
  c=$(f D2 1 NOT-INVARIANT); c=${c:-0}
  echo "information: without D2, ILLEGAL moves: NOT-INVARIANT $c"
elif [ "$MODE" = invar ]; then
  python3 orb474.py tdist 5 > "$OUT/tdist.txt" 2>&1; cat "$OUT/tdist.txt"
  bad=$(grep -o 't=[0-9]*: finite [0-9]* infinite [0-9]*' "$OUT/tdist.txt" | awk '{t=substr($1,3)+0; if ($5 > 0 && (t < 3 || t > 5)) n++} END{print n+0}')
  ti=$(sed -n 's/.* infinite \([0-9]*\)$/\1/p' "$OUT/tdist.txt")
  echo "tdist: infinite-type pairs $ti (must be 528), outside t = 3..5: $bad (must be 0)"; [ "${ti:-0}" -eq 528 ] && [ "$bad" -eq 0 ] || st=1
  for p in $(seq 0 $((NP - 1))); do echo "invar 5 3,4,5 $p $NP"; done > "$OUT/invar.args"
  xargs -P "$PAR" -L 1 bash -c 'run "$@"' _ < "$OUT/invar.args" > "$OUT/invar.txt" 2>&1
  grep -v "^  pair" "$OUT/invar.txt"
  L=$(grep "^ORBINVAR" "$OUT/invar.txt"); nk=$(echo "$L" | grep -c ORBINVAR)
  sm() { echo "$L" | sed "s/.*$1 \([0-9]*\).*/\1/" | awk '{s+=$1} END{print s+0}'; }
  ip=$(sm "infinite (d,A)"); nc=$(sm chains); nl=$(sm "legal images"); cl=$(sm CHANGED-LEGAL); nr=$(sm "reversed images"); cr=$(sm changed-reversed)
  echo "invar: $nk of $NP parts, pairs $ip (must be 528), chains $nc, legal images $nl, CHANGED-LEGAL $cl (must be 0), reversed images $nr, changed $cr (must be > 0)"
  [ "$nk" -eq "$NP" ] && [ "$ip" -eq 528 ] && [ "$nl" -gt 0 ] && [ "$cl" -eq 0 ] && [ "$cr" -gt 0 ] || st=1
else echo "unknown mode $MODE"; st=1
fi
echo "overall ok=$((1 - st))"
if [ -n "${JOB_CACHE:-}" ]; then D=$JOB_CACHE/m474o/$MODE-$(date +%Y%m%d-%H%M%S); mkdir -p "$D" && cp "$OUT"/*.txt "$OUT"/*.args "$D"/ && echo "copied to $D"; fi
exit $st
