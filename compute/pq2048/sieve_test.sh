#!/bin/bash
# The step sieve (PQ2048_SIEVE, README "The step sieve") against the walk without it: sieve_test.sh OUT MODE LOGQ D...
# tree.g from the root 2^D, whole, NMAX = LOGQ - 1, COVERMAX 10 (every parent up to 2^NMAX searched for LOGQ <= 11),
# DUMPLEVEL none, three runs: without the sieve (0), with it (1), and with the deliberately wrong sieve PQ2048_SIEVENEG
# (n: every step after the first dropped) as a negative control.  MODE plain: only the step rules; MODE run: the
# flags of the 2^12 rank-4 run (THMA THMA1 THMB TAH19 TIGHT LIBROOT NOSTAB STREAM STREAMFILE GZ; under pqrun.sh with
# PQ2048_GZ=1).  Per rank: candidate lines (COMPACT: order, id, rank, pc code, involution) compared byte for byte, the
# counters without ms_*, cut, calls and sieve; "sieve" shows how often the rule acted.  Exit 1 if 0 and 1 differ.
out=$1 mode=$2 logq=$3; shift 3; mkdir -p "$out"
here=$(cd "$(dirname "$0")" && pwd); GAP=${GAP:-gap}; rc=0
case $mode in
  plain) fl="PQ2048_GZ=0 PQ2048_STREAM=0 PQ2048_STREAMFILE=0";;
  run) fl="PQ2048_THMA=1 PQ2048_THMA1=1 PQ2048_THMB=1 PQ2048_TAH19=1 PQ2048_TIGHT=1 PQ2048_LIBROOT=1 PQ2048_NOSTAB=1 PQ2048_STREAM=1 PQ2048_STREAMFILE=1 PQ2048_GZ=${PQ2048_GZ:-0}";;
  *) echo "MODE: plain or run"; exit 2;;
esac
for D in "$@"; do
  for v in 0 1 n; do
    case $v in 0) sv="PQ2048_SIEVE=0";; 1) sv="PQ2048_SIEVE=1";; n) sv="PQ2048_SIEVE=1 PQ2048_SIEVENEG=1";; esac
    b=$out/t_${mode}_${logq}_${D}_$v; s=$(date +%s); mkdir -p "$b.tmp"
    ( cd "$here" && printf "%s\n" "D:=$D;; STEPRULES:=true;; COMPACT:=true;; NMAX:=$((logq - 1));; LOGQ:=$logq;; COVERMAX:=10;; STATFILE:=\"$b.json\";; OUTFILE:=\"$b.jsonl\";;" \
      | cat - tree.g | env $fl $sv TMPDIR="$b.tmp" "$GAP" -q -b -o 6g --quitonbreak > "$b.log" 2>&1 )
    r=$?; rm -rf "$b.tmp"
    [ -s "$b.json" ] || { echo "$mode 2^$logq rank $D sieve $v: FAILED rc $r"; tail -5 "$b.log"; exit 1; }
    echo "$mode 2^$logq rank $D sieve $v: rc $r sec $(( $(date +%s) - s )) candidates $(wc -l < "$b.jsonl")"
  done
  a=$out/t_${mode}_${logq}_${D}
  if cmp -s "$a"_0.jsonl "$a"_1.jsonl; then echo "  sieve: candidates SAME byte for byte ($(wc -l < "$a"_1.jsonl))"
  else echo "  sieve: candidates DIFFERENT"; rc=1; fi
  if cmp -s "$a"_0.jsonl "$a"_n.jsonl; then echo "  negative control: candidates same (the control did not bite)"
  else echo "  negative control: candidates DIFFERENT, as it must be ($(wc -l < "$a"_n.jsonl) lines)"; fi
  python3 - "$a" <<'PY' || rc=1
import json, sys
a = sys.argv[1]
x, y, z = (json.load(open(f"{a}_{v}.json")) for v in "01n")
skip = lambda k: k.startswith("ms_") or k in ("cut", "calls", "sieve", "thmA", "thmA1", "thmB", "tah19")
keys = sorted(set(x) | set(y))
bad = [k for k in keys if not skip(k) and x.get(k) != y.get(k)]
print("  sieve: counters", "SAME" if not bad else "DIFFERENT " + str(bad), "(but cut, calls, thmA, thmA1, thmB, tah19, ms_*);",
      "sieve", y.get("sieve"), "; cut", x["cut"], "->", y["cut"])
ms = lambda r: sum(sum(v) for k, v in r.items() if k.startswith("ms_"))
print("  CPU ms", ms(x), "->", ms(y), "; vert", x["vert"], "par", x["par"], "cand", x["cand"])
print("  negative control: vert", z["vert"], "par", z["par"], "cand", z["cand"])
sys.exit(1 if bad else 0)
PY
done
exit $rc
