#!/bin/bash
# The step sieve in a split run (DEFERFILE, STARTFILE pieces): sieve_split_test.sh OUT D LOGQ L1 L2 [PAR]
# run_rank.sh with and without PQ2048_SIEVE=1 (stage L may fail without python-flint: only A/B/C are compared).
# Compared: the candidate codes of all pieces (sorted), the dump of stage A and the deferred lines;
# the summed counters of A, B and C (without ms_*, cut, calls, sieve).  Exit 1 if the candidates differ.
out=$1 d=$2 logq=$3 l1=$4 l2=$5 par=${6:-2}; mkdir -p "$out"
here=$(cd "$(dirname "$0")" && pwd)
for v in 0 1; do
  s=$(date +%s)
  LOGQ=$logq COMPACT=true PQ2048_SIEVE=$v "$here/run_rank.sh" "$d" "$out/r$v" "$par" "$l1" "$l2" > "$out/r$v.log" 2>&1
  echo "split rank $d 2^$logq sieve $v: rc $? sec $(( $(date +%s) - s ))"
  cat "$out/r$v"/A/a.jsonl "$out/r$v"/B/b_*.jsonl "$out/r$v"/C/c_*.jsonl 2>/dev/null | grep -o '"code":[0-9]*' | sort > "$out/codes$v"
done
rc=0
if cmp -s "$out/codes0" "$out/codes1"; then echo "  candidates SAME ($(wc -l < "$out/codes1"))"; else echo "  candidates DIFFERENT"; rc=1; fi
cmp -s "$out/r0/A/dump.jsonl" "$out/r1/A/dump.jsonl" && echo "  stage A dump same" || echo "  stage A dump differs"
echo "  deferred lines: $(wc -l < "$out/r0/A/defer.jsonl") without, $(wc -l < "$out/r1/A/defer.jsonl") with the sieve"
python3 - "$out" <<'PY'
import json, sys, glob
def tot(r):
    t = {}
    for f in [f"{r}/A/a.json"] + glob.glob(f"{r}/B/b_*.json") + glob.glob(f"{r}/C/c_*.json"):
        for k, v in json.load(open(f)).items():
            if isinstance(v, list):
                a = t.setdefault(k, [])
                a += [0] * (len(v) - len(a))
                for i, x in enumerate(v): a[i] += x
    return t
o = sys.argv[1]; x, y = tot(o + "/r0"), tot(o + "/r1")
skip = lambda k: k.startswith("ms_") or k in ("cut", "calls", "sieve", "thmA", "thmA1", "thmB", "tah19")
def strip(a):
    a = list(a)
    while a and a[-1] == 0: a.pop()
    return a
bad = [k for k in sorted(set(x) | set(y)) if not skip(k) and strip(x.get(k, [])) != strip(y.get(k, []))]
print("  counters", "SAME" if not bad else "DIFFERENT " + str(bad), "; sieve", y.get("sieve"), "; vert", x.get("vert"), "par", x.get("par"), "cand", x.get("cand"))
for k in bad: print("   ", k, x.get(k), y.get(k))
PY
exit $rc
