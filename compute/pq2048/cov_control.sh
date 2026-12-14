#!/bin/bash
# cov_control.sh OUT REF MODE D... — "nothing lost" for COVERMAX = LOGQ - 1 (MATH-40, 30.11.2026) on 2^10, where the
# answer is known: tree.g whole from 2^D with LOGQ 10, NMAX 9 and COVERMAX 9 = NMAX (the parents of order 2^9 are
# leaves, as the parents of order 2^11 are at 2^12), with the step sieve, against REF/t_MODE_10_D_1.jsonl of
# sieve_test.sh (COVERMAX 10 there, which at LOGQ 10 also searched every parent; kimmy m40-sieve-ctl10), or, when REF
# has none, one made here the same way first (its counts by order are printed: for plain they are those of SmallGroups).  MODE plain
# or run (as sieve_test.sh).  Per rank, three runs:
#   c9   COVERMAX 9 with PARFILE: candidate lines must equal REF byte for byte, PARFILE must have par[2^9] lines;
#   c8   COVERMAX 8 with COVERLOW (the bug of the 2^12 runs, one level down): must lose exactly the candidates of
#        order 2^10 and keep the others byte for byte (ids aside);
#   g8   COVERMAX 8 without COVERLOW: tree.g must stop with its error, writing no stat file.
# Exit 1 on any failure.
out=$1 ref=$2 mode=$3; shift 3; mkdir -p "$out"
here=$(cd "$(dirname "$0")" && pwd); GAP=${GAP:-gap}; rc=0
case $mode in
  plain) fl="PQ2048_GZ=0 PQ2048_STREAM=0 PQ2048_STREAMFILE=0 PQ2048_THMA=0 PQ2048_THMA1=0 PQ2048_THMB=0 PQ2048_TAH19=0 PQ2048_TIGHT=0 PQ2048_LIBROOT=0 PQ2048_NOSTAB=0";;
  run) fl="PQ2048_THMA=1 PQ2048_THMA1=1 PQ2048_THMB=1 PQ2048_TAH19=1 PQ2048_TIGHT=1 PQ2048_LIBROOT=1 PQ2048_NOSTAB=1 PQ2048_STREAM=1 PQ2048_STREAMFILE=1 PQ2048_GZ=${PQ2048_GZ:-0}";;
  *) echo "MODE: plain or run"; exit 2;;
esac
for D in "$@"; do
  r=$ref/t_${mode}_10_${D}_1
  if [ ! -s "$r.json" ]; then
    # no reference yet: made here as sieve_test.sh makes it (COVERMAX 10, with the sieve; the code of the run)
    mkdir -p "$ref" "$r.tmp"; s=$(date +%s)
    ( cd "$here" && printf "%s\n" "D:=$D;; STEPRULES:=true;; COMPACT:=true;; NMAX:=9;; LOGQ:=10;; COVERMAX:=10;; STATFILE:=\"$r.json\";; OUTFILE:=\"$r.jsonl\";;" \
      | cat - tree.g | env $fl PQ2048_SIEVE=1 TMPDIR="$r.tmp" "$GAP" -q -b -o 6g --quitonbreak > "$r.log" 2>&1 )
    echo "$mode 2^10 rank $D reference (COVERMAX 10): rc $? sec $(( $(date +%s) - s ))"; rm -rf "$r.tmp"
  fi
  [ -s "$r.json" ] || { echo "no reference $r"; exit 1; }
  python3 -c "import json,sys; print('  reference cand by order 2^1..:', json.load(open(sys.argv[1]))['cand'])" "$r.json"
  for v in c9 c8 g8; do
    case $v in c9) cm="COVERMAX:=9;;";; c8) cm="COVERMAX:=8;; COVERLOW:=true;;";; g8) cm="COVERMAX:=8;;";; esac
    b=$out/${mode}_${D}_$v; s=$(date +%s); mkdir -p "$b.tmp"
    ( cd "$here" && printf "%s\n" "D:=$D;; STEPRULES:=true;; COMPACT:=true;; NMAX:=9;; LOGQ:=10;; $cm STATFILE:=\"$b.json\";; OUTFILE:=\"$b.jsonl\";; PARFILE:=\"$b.par\";;" \
      | cat - tree.g | env $fl PQ2048_SIEVE=1 TMPDIR="$b.tmp" "$GAP" -q -b -o 6g --quitonbreak > "$b.log" 2>&1 )
    echo "$mode 2^10 rank $D $v: rc $? sec $(( $(date +%s) - s ))"; rm -rf "$b.tmp"
  done
  python3 - "$r" "$out/${mode}_${D}" <<'PY' || rc=1
import json, os, re, sys
r, b = sys.argv[1], sys.argv[2]
L = lambda f: [l for l in open(f) if l.strip()] if os.path.exists(f) else []
noid = lambda ls: [re.sub(r'"id":\d+,', '', l, count=1) for l in ls]
order = lambda l: int(re.match(r'\{"order":(\d+),', l).group(1))
ref = L(r + ".jsonl"); c9 = L(b + "_c9.jsonl"); c8 = L(b + "_c8.jsonl")
s9 = json.load(open(b + "_c9.json")); ok = True
def say(c, m):
    global ok; ok &= c; print("  ", "ok  " if c else "FAIL", m)
say(c9 == ref, f"c9: candidate lines equal to the reference byte for byte ({len(c9)} / {len(ref)}; order 2^10: {sum(order(l) == 1024 for l in c9)})")
par9 = (s9["par"] + [0] * 10)[8]
say(len(L(b + "_c9.par")) == par9, f"c9: PARFILE {len(L(b + '_c9.par'))} lines = par[2^9] {par9}")
say(noid(c8) == noid([l for l in ref if order(l) < 1024]), f"c8: exactly the candidates of order < 2^10 ({len(c8)}), lost {len(ref) - len(c8)} of order 2^10")
# the known answer (plain = step rules only: SmallGroups and the 2^10 run of MATH-37): candidates by order
known = {2: [3, 4, 12, 21, 15], 3: [7, 43, 128, 301], 4: [9, 150, 2756]}
D = int(b.rsplit("_", 1)[1])
if b.rsplit("/", 1)[1].startswith("plain") and D in known:
    by = [sum(order(l) == 1 << e for l in c9) for e in range(6, 11)]
    want = ([0] * 5 + known[D])[-5:]
    say(by == want, f"c9: candidates of orders 2^6..2^10 {by}, known {want}")
    say(len(ref) - len(c8) > 0, "c8: the negative control lost something")
g8log = open(b + "_g8.log").read()
say(not os.path.exists(b + "_g8.json") and "COVERMAX = 8 < NMAX = 9" in g8log, "g8: tree.g stopped with its error")
sys.exit(0 if ok else 1)
PY
done
exit $rc
