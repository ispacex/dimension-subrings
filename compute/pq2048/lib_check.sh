#!/bin/bash
# lib_check.sh RUN OUT PAR TLIM NORD NDEF NLIB NC [SEED] — pieces of a finished run_rank.sh run (RUN, e.g. the 2^12 rank-4 run
# m40-r4-12c, made with the anupq 3.3.2 GAP library) walked again with whatever GAP/pq pqrun.sh now gives (since MATH-40,
# 2.12.2026: the fork's GAP library, not only its binary) and the PQ2048_* flags in the environment (give the run's own),
# and compared with the old result exactly: every counter of the stat file except the timings ms_*, the candidate lines,
# the dump and the PARFILE (each sorted).  A random sample (python random, SEED, default 1) of NORD ordinary pieces of B
# (B/in_NNNN), NDEF deferred ones (B/in_dNNNNN, not closed by the sieve), NLIB id-range (LIBROOT) ones (B/in_dNNNNN or in_dLNNNN with "ids") and
# NC pieces of C (Cin/c_NNNN), among those with an old stat file; PAR at a time, each at most TLIM seconds (one that
# runs out is reported as unchecked, not as a difference).  The run's parameters (D, LOGQ, COVERMAX, COMPACT, DUMPLEVEL
# of B = L2) are read from RUN: D and LOGQ from the environment (default 4 and 12), COMPACT=true, L2=9, as in m40-r4-12c.
# Exit 1 on a difference.  Run under pqrun.sh (with PQ2048_GZ=1 for GZ), GAP = $GAP.
here=$(cd "$(dirname "$0")" && pwd)
run=$1 out=$2 par=$3 tlim=$4 nord=$5 ndef=$6 nlib=$7 nc=$8 seed=${9:-1}; mkdir -p "$out"
D=${D:-4} LOGQ=${LOGQ:-12}; COVERMAX=${COVERMAX:-$((LOGQ - 1))}; L2=${L2:-9}; COMPACT=${COMPACT:-true}
export here run out tlim D LOGQ COVERMAX L2 COMPACT GAP=${GAP:-gap} GAPMEM=${GAPMEM:-2500m}
python3 - "$run" "$nord" "$ndef" "$nlib" "$nc" "$seed" > "$out/pieces.txt" <<'PY'
import os, random, re, sys
run, nord, ndef, nlib, nc, seed = sys.argv[1], *map(int, sys.argv[2:7])
B = os.listdir(os.path.join(run, "B")); C = set(os.listdir(os.path.join(run, "C"))) if os.path.isdir(os.path.join(run, "C")) else set()
done = lambda i: ("b_" + i + ".json") in B
ordi = sorted(f[3:] for f in B if re.fullmatch(r"in_\d+", f) and done(f[3:]))
ids = lambda f: '"ids"' in open(os.path.join(run, "B", f)).read()   # an id-range (LIBROOT) piece
dfr = sorted(f[3:] for f in B if re.fullmatch(r"in_dL?\d+", f) and done(f[3:]) and not ids(f))
lib = sorted(f[3:] for f in B if re.fullmatch(r"in_dL?\d+", f) and done(f[3:]) and ids(f))
cs = sorted(f for f in os.listdir(os.path.join(run, "Cin")) if re.fullmatch(r"c_\d+", f) and f + ".json" in C) \
     if os.path.isdir(os.path.join(run, "Cin")) else []
r = random.Random(seed)
pick = lambda a, n: sorted(r.sample(a, min(n, len(a))))
print(f"# available: ordinary {len(ordi)}, deferred {len(dfr)}, LIBROOT {len(lib)}, C {len(cs)}", file=sys.stderr)
for i in pick(ordi, nord) + pick(dfr, ndef) + pick(lib, nlib): print("B/" + i)
for i in pick(cs, nc): print("C/" + i)
PY
echo "pieces: $(wc -l < "$out/pieces.txt")"
one() {
  st=${1%%/*} id=${1#*/} w=$out/${1//\//_}
  case $st in B) in=$run/B/in_$id ref=$run/B/b_$id dl="DUMPLEVEL:=$L2;; DUMPFILE:=\"$w.dump\";;"
                 grep -q '"ids"' "$in" && dl="";;
              C) in=$run/Cin/$id ref=$run/C/$id dl="";; esac
  [ -s "$w.json" ] && return 0
  mkdir -p "$w.tmp"; s=$(date +%s)
  ( cd "$here" && printf '%s\n' "D:=$D;; STEPRULES:=true;; COMPACT:=$COMPACT;; NMAX:=$((LOGQ - 1));; LOGQ:=$LOGQ;; COVERMAX:=$COVERMAX;; STARTFILE:=\"$in\";; $dl STATFILE:=\"$w.json\";; OUTFILE:=\"$w.jsonl\";; PARFILE:=\"$w.par\";;" \
    | cat - tree.g | TMPDIR="$w.tmp" timeout -k 10 "$tlim" "$GAP" -q -b -o "$GAPMEM" --quitonbreak > "$w.log" 2>&1 )
  rc=$?; rm -rf "$w.tmp"
  [ $rc = 124 ] || [ $rc = 137 ] && rm -f "$w.json"
  echo "$1 rc $rc sec $(( $(date +%s) - s ))" >> "$out/time.txt"
}
export -f one
xargs -P "$par" -I{} bash -c 'one {}' < "$out/pieces.txt"
python3 - "$run" "$out" <<'PY'
import json, os, sys
run, out = sys.argv[1], sys.argv[2]
pieces = [l.strip() for l in open(os.path.join(out, "pieces.txt")) if l.strip()]
rc = {}
for l in open(os.path.join(out, "time.txt")):
    p, _, r, _, s = l.split(); rc[p] = (int(r), int(s))
def lines(f): return sorted(open(f)) if os.path.exists(f) else []
bad = unchecked = 0
for p in pieces:
    st, i = p.split("/", 1); w = os.path.join(out, p.replace("/", "_"))
    ref = os.path.join(run, "B", "b_" + i) if st == "B" else os.path.join(run, "C", i)
    par = os.path.join(run, "B", "par_" + i + ".jsonl") if st == "B" else os.path.join(run, "C", "par_" + i + ".jsonl")
    r, s = rc.get(p, (None, None))
    if r in (124, 137): print(p, f"UNCHECKED: over the time limit ({s} s)"); unchecked += 1; continue
    if not os.path.exists(w + ".json"): print(p, f"FAILED: no stat, rc {r}"); bad += 1; continue
    x, y = json.load(open(ref + ".json")), json.load(open(w + ".json"))
    keys = sorted(k for k in set(x) | set(y) if not k.startswith("ms"))
    errs = [k for k in keys if x.get(k) != y.get(k)]
    if lines(ref + ".jsonl") != lines(w + ".jsonl"): errs.append("candidate lines")
    if st == "B" and lines(os.path.join(run, "B", "dump_" + i + ".jsonl")) != lines(w + ".dump"): errs.append("dump")
    if lines(par) != lines(w + ".par"): errs.append("PARFILE")
    print(p, "OK" if not errs else "DIFFERENT " + str(errs), f"; {s} s (old ms_desc {sum(x.get('ms_desc', []))}, new {sum(y.get('ms_desc', []))})",
          "; cand", sum(y.get("cand", [])))
    bad += bool(errs)
print("pieces", len(pieces), "differing", bad, "unchecked", unchecked)
sys.exit(1 if bad else 0)
PY
